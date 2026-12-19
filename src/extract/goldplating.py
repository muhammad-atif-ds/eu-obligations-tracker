"""Compare each Flemish obligation with its EU directive: python -m src.extract.goldplating

"Gold-plating" means that a national law asks more than the EU directive it puts into law.
For every Flemish obligation:
1. Find the closest obligations in the directives the law implements. The texts are in two
   languages, so we compare meaning, not words: a multilingual embedding model turns each
   sentence into numbers, and sentences with a similar meaning get similar numbers.
2. Ask the local LLM to compare the Flemish sentence with those EU sentences: does Flanders
   only put the EU duty into practice, or does it ask more ("stricter" or "extra")?

The results are candidates for a person to review, never legal conclusions.
Like raw.llm_answers, raw.embeddings and raw.goldplating_answers are never cleared: a sentence
is only sent again when its text, the EU sentences it is compared with, the model or the prompt
version changes.
"""

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import requests

from src.extract.llm import LlmError, OllamaUnreachable, chat, ollama_url
from src.load.database import read_table, save_table
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)

BATCH = 50  # answers are saved after every batch, so a stopped run loses little
EMBED_BATCH = 64

# Raise this number when the prompt changes, so saved answers from an older prompt are not reused
PROMPT_VERSION = 1

MATCH_COLUMNS = ["flemish_obligation_id", "rank", "sentence_id", "similarity"]
VERDICTS = ["implements", "stricter", "extra", "government_task", "not_an_obligation"]
# How each verdict is shown to people (dashboard and review page)
VERDICT_NAMES = {
    "stricter": "Stricter than the EU",
    "extra": "Not in the EU directive",
    "implements": "Implements the EU rule",
    "government_task": "Task for the government",
    "not_an_obligation": "Not an obligation",
}
ADDRESSEES = ["business", "citizen", "government", "other"]
GOES_BEYOND = ["stricter", "extra"]  # the verdicts that make a gold-plating candidate
COMPARISONS = ["flemish_asks_more", "same", "flemish_asks_less", "cannot_compare"]

# The LLM only answers simple questions of fact. The verdict is decided by code from those
# answers (see decide()), because a small model is bad at judging "is this more than the EU?"
# directly: it then calls almost everything stricter.
PROMPT = """Compare a sentence from a Flemish law with sentences from the EU directive that the \
law puts into Flemish law.

Flemish sentence (Dutch), from "{law_title}":
{flemish}

EU sentences, found automatically in {directives}:
{eu_sentences}

Answer these questions about the Flemish sentence:
- creates_duty: true if it requires someone to do or not do something. False for definitions,
  permissions ("kan", "mag"), exceptions, and changes to another law.
- addressee: who must act: business (companies, operators, farmers), citizen (people),
  government (only if the sentence names a government body that must act: the Flemish
  government, a minister, an agency, a municipality) or other (no one is named, for example
  a rule for an installation, a product or an activity).
- same_subject: the number of the EU sentence about the same subject (the same activity,
  substance, document or procedure), or the EU duty that the Flemish sentence works out in
  detail. 0 if none of them is about that subject.
- flemish_rule: the concrete number, limit, deadline, frequency or group covered in the Flemish
  sentence, in English, or null if it has none.
- eu_rule: the concrete number, limit, deadline, frequency or group covered for the same thing in
  that EU sentence, or null if it has none. Never invent one.
- comparison: compare flemish_rule with eu_rule. flemish_asks_more (a lower limit, a shorter
  deadline, more often, more covered), same, flemish_asks_less, or cannot_compare (a rule is
  missing, or they are about different things).
- reason: at most 25 words in English.

Start with "reason"."""

SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "creates_duty": {"type": "boolean"},
        "addressee": {"type": "string", "enum": ADDRESSEES},
        "same_subject": {"type": "integer"},
        "flemish_rule": {"type": ["string", "null"]},
        "eu_rule": {"type": ["string", "null"]},
        "comparison": {"type": "string", "enum": COMPARISONS},
    },
    "required": [
        "reason", "creates_duty", "addressee", "same_subject",
        "flemish_rule", "eu_rule", "comparison",
    ],
}  # fmt: skip


def empty(value: object) -> bool:
    """True for a missing answer, also when the model wrote the word "null"."""
    return not isinstance(value, str) or value.strip().lower() in ("", "null", "none", "n/a")


def decide(answer: dict, similarity: float, min_similarity: float) -> str:
    """The verdict, from the facts the LLM gave. The order of the checks matters.

    `similarity` is how close in meaning the matched EU sentence is (from the embeddings).
    "stricter" needs a close one: the LLM sometimes compares two rules about different things.
    """
    if not answer["creates_duty"]:
        return "not_an_obligation"
    if answer["addressee"] == "government":
        return "government_task"
    if answer["same_subject"] == 0:
        return "extra"  # no EU sentence close in meaning is about this subject
    both_rules = not empty(answer["flemish_rule"]) and not empty(answer["eu_rule"])
    if answer["comparison"] == "flemish_asks_more" and both_rules and similarity >= min_similarity:
        return "stricter"
    return "implements"


CREATE_TABLES = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.embeddings (
    text_hash VARCHAR,
    model VARCHAR,
    vector FLOAT[],
    PRIMARY KEY (text_hash, model)
);
CREATE TABLE IF NOT EXISTS raw.goldplating_answers (
    flemish_obligation_id VARCHAR PRIMARY KEY,
    text VARCHAR,
    eu_sentence_ids VARCHAR,
    model VARCHAR,
    prompt_version INTEGER,
    verdict VARCHAR,
    creates_duty BOOLEAN,
    addressee VARCHAR,
    eu_match_sentence_id VARCHAR,
    flemish_rule VARCHAR,
    eu_rule VARCHAR,
    comparison VARCHAR,
    reason VARCHAR,
    seconds DOUBLE,
    answered_at TIMESTAMP
);
"""

# Each Flemish obligation, with the directives its law implements
FLEMISH = """
SELECT DISTINCT obligations.flemish_obligation_id, obligations.codex_id, sentences.text,
       laws.title AS law_title, measures.celex_id
FROM raw.flemish_obligations AS obligations
JOIN raw.flemish_sentences AS sentences USING (flemish_sentence_id)
JOIN raw.flemish_laws AS laws ON laws.codex_id = obligations.codex_id
JOIN raw.belgian_measures AS measures ON measures.codex_id = obligations.codex_id
WHERE NOT laws.is_federal
"""

# The EU obligations that the LLM did not reject
EU = """
SELECT obligations.sentence_id, obligations.celex_id, sentences.text
FROM raw.obligations AS obligations
JOIN raw.sentences AS sentences USING (sentence_id)
LEFT JOIN raw.llm_answers AS answers USING (sentence_id)
WHERE answers.is_obligation IS DISTINCT FROM false
"""


def create_tables(database: Path) -> None:
    """Create the two tables that are never cleared, if they don't exist yet."""
    with duckdb.connect(str(database)) as connection:
        connection.execute(CREATE_TABLES)


def text_hash(text: str) -> str:
    """A short fingerprint of a text, used as the key of its saved embedding."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def embed(texts: list[str], settings: dict) -> list[list[float]]:
    """Ask Ollama for the embeddings of these texts."""
    model = settings["goldplating"]["embedding_model"]
    try:
        response = requests.post(
            f"{ollama_url(settings)}/api/embed",
            json={"model": model, "input": texts},
            timeout=settings["llm"]["timeout_seconds"],
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise OllamaUnreachable(
            f"No embeddings from Ollama. Is the model downloaded (ollama pull {model})? {error}"
        ) from error
    return response.json()["embeddings"]


def embeddings_for(texts: list[str], database: Path, settings: dict) -> np.ndarray:
    """One row of numbers per text, of length 1. New texts are embedded and saved."""
    model = settings["goldplating"]["embedding_model"]
    hashes = [text_hash(text) for text in texts]
    with duckdb.connect(str(database), read_only=True) as connection:
        saved = connection.execute(
            "SELECT text_hash, vector FROM raw.embeddings WHERE model = ?", [model]
        ).df()
    vectors = dict(zip(saved["text_hash"], saved["vector"]))

    missing = list({h: t for h, t in zip(hashes, texts) if h not in vectors}.items())
    logger.info("%s texts, %s new to embed with %s", len(set(hashes)), len(missing), model)
    for start in range(0, len(missing), EMBED_BATCH):
        batch = missing[start : start + EMBED_BATCH]
        new = pd.DataFrame(
            {
                "text_hash": [h for h, _ in batch],
                "model": model,
                "vector": embed([text for _, text in batch], settings),
            }
        )
        with duckdb.connect(str(database)) as connection:
            connection.register("new", new)
            connection.execute("INSERT INTO raw.embeddings SELECT * FROM new")
        vectors.update(zip(new["text_hash"], new["vector"]))

    matrix = np.array([vectors[h] for h in hashes], dtype=np.float32)
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def free_gpu(settings: dict) -> None:
    """Unload the embedding model, so the LLM has the whole GPU."""
    model = settings["goldplating"]["embedding_model"]
    try:
        requests.post(
            f"{ollama_url(settings)}/api/generate",
            json={"model": model, "keep_alive": 0},
            timeout=60,
        )
    except requests.RequestException:
        pass  # not a problem: Ollama unloads it later by itself


def closest_eu_sentences(
    flemish: pd.DataFrame, eu: pd.DataFrame, database: Path, settings: dict
) -> pd.DataFrame:
    """For each Flemish obligation, the closest EU obligations of its own directives.

    Returns one row per Flemish obligation and match: flemish_obligation_id, rank,
    sentence_id and similarity (1 = the same meaning).
    """
    candidates = settings["goldplating"]["candidates"]
    flemish_vectors = embeddings_for(flemish["text"].tolist(), database, settings)
    eu_vectors = embeddings_for(eu["text"].tolist(), database, settings)

    rows = []
    obligations = flemish.reset_index(drop=True).groupby("flemish_obligation_id")
    for obligation_id, group in obligations:
        # Its law can implement several directives: compare with all of them
        allowed = np.flatnonzero(eu["celex_id"].isin(group["celex_id"]).to_numpy())
        if len(allowed) == 0:
            continue
        similarity = eu_vectors[allowed] @ flemish_vectors[group.index[0]]
        for rank, best in enumerate(np.argsort(-similarity)[:candidates], start=1):
            rows.append(
                {
                    "flemish_obligation_id": obligation_id,
                    "rank": rank,
                    "sentence_id": eu["sentence_id"].iloc[allowed[best]],
                    "similarity": round(float(similarity[best]), 4),
                }
            )
    return pd.DataFrame(rows, columns=MATCH_COLUMNS)


def build_prompt(question: dict, settings: dict) -> str:
    """The question for one Flemish obligation and its closest EU sentences."""
    limit = settings["goldplating"]["eu_characters"]
    eu_sentences = "\n".join(
        f"{number}. {text[:limit]}" for number, text in enumerate(question["eu_texts"], start=1)
    )
    return PROMPT.format(
        law_title=question["law_title"][:300],
        flemish=question["text"][: settings["goldplating"]["flemish_characters"]],
        directives=", ".join(question["celex_ids"]),
        eu_sentences=eu_sentences,
    )


def ask_one(question: dict, settings: dict) -> dict | None:
    """Ask the LLM about one Flemish obligation. Returns None if its answer could not be used."""
    try:
        answer = chat(
            build_prompt(question, settings), SCHEMA, settings, settings["llm"]["context_tokens"]
        )
        if not isinstance(answer.get("creates_duty"), bool) or answer.get("addressee") not in (
            ADDRESSEES
        ):
            raise LlmError(f"Unusable answer: {answer}")
    except OllamaUnreachable:
        raise  # stop the whole step: no other question will get an answer either
    except LlmError as error:
        logger.warning("No usable answer for %s: %s", question["flemish_obligation_id"], error)
        return None

    ids = question["eu_sentence_ids"]
    number = answer.get("same_subject")
    if not isinstance(number, int) or not 0 <= number <= len(ids):
        number = 0  # a number that points to no sentence counts as "none"
    answer["same_subject"] = number
    if answer.get("comparison") not in COMPARISONS:
        answer["comparison"] = "cannot_compare"
    return {
        "flemish_obligation_id": question["flemish_obligation_id"],
        "text": question["text"],
        "eu_sentence_ids": ",".join(ids),
        "model": settings["llm"]["model"],
        "prompt_version": PROMPT_VERSION,
        "verdict": decide(
            answer,
            question["similarities"][number - 1] if number else 0.0,
            settings["goldplating"]["min_similarity_stricter"],
        ),
        "creates_duty": answer["creates_duty"],
        "addressee": answer["addressee"],
        "eu_match_sentence_id": ids[number - 1] if number else None,
        "flemish_rule": None if empty(answer.get("flemish_rule")) else answer["flemish_rule"],
        "eu_rule": None if empty(answer.get("eu_rule")) else answer["eu_rule"],
        "comparison": answer["comparison"],
        "reason": answer["reason"],
        "seconds": answer["seconds"],
        "answered_at": pd.Timestamp.now("UTC").tz_localize(None),
    }


def questions_to_ask(
    flemish: pd.DataFrame, matches: pd.DataFrame, eu: pd.DataFrame, database: Path, model: str
) -> list[dict]:
    """One question per Flemish obligation that has no matching saved answer yet."""
    saved = read_table(
        database,
        "SELECT flemish_obligation_id, text, eu_sentence_ids FROM raw.goldplating_answers "
        f"WHERE model = '{model}' AND prompt_version = {PROMPT_VERSION}",
    )
    done = set(zip(saved["flemish_obligation_id"], saved["text"], saved["eu_sentence_ids"]))
    eu_text = dict(zip(eu["sentence_id"], eu["text"]))
    ranked = matches.sort_values(["flemish_obligation_id", "rank"]).groupby("flemish_obligation_id")

    questions = []
    for obligation_id, group in flemish.groupby("flemish_obligation_id"):
        if obligation_id not in ranked.groups:
            continue
        closest = ranked.get_group(obligation_id)
        ids = closest["sentence_id"].tolist()
        first = group.iloc[0]
        if (obligation_id, first["text"], ",".join(ids)) in done:
            continue
        questions.append(
            {
                "flemish_obligation_id": obligation_id,
                "text": first["text"],
                "law_title": first["law_title"],
                "celex_ids": sorted(group["celex_id"].unique()),
                "eu_sentence_ids": ids,
                "similarities": closest["similarity"].tolist(),
                "eu_texts": [eu_text[sentence_id] for sentence_id in ids],
            }
        )
    return questions


def save_answers(database: Path, answers: pd.DataFrame) -> None:
    """Add answers, replacing any older answer for the same Flemish obligation."""
    with duckdb.connect(str(database)) as connection:
        connection.register("new_answers", answers)
        connection.execute(
            "DELETE FROM raw.goldplating_answers WHERE flemish_obligation_id IN "
            "(SELECT flemish_obligation_id FROM new_answers)"
        )
        connection.execute("INSERT INTO raw.goldplating_answers BY NAME SELECT * FROM new_answers")


def run(settings: dict) -> int:
    """Match every Flemish obligation to EU obligations and ask the LLM. Returns answers given."""
    database = ROOT / settings["paths"]["database"]
    create_tables(database)
    if not settings["llm"]["enabled"]:
        # dbt reads the matches table, so it must exist, even empty
        save_table(database, "raw.goldplating_matches", pd.DataFrame(columns=MATCH_COLUMNS))
        logger.info("The LLM step is switched off in settings.yaml, so nothing is compared")
        return 0

    flemish = read_table(database, FLEMISH)
    eu = read_table(database, EU)
    eu = eu[eu["celex_id"].isin(flemish["celex_id"])].reset_index(drop=True)
    matches = closest_eu_sentences(flemish, eu, database, settings)
    save_table(database, "raw.goldplating_matches", matches)
    free_gpu(settings)

    questions = questions_to_ask(flemish, matches, eu, database, settings["llm"]["model"])
    workers = settings["llm"]["workers"]
    logger.info("%s Flemish obligations to compare (%s workers)", len(questions), workers)
    answered = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(0, len(questions), BATCH):
            batch = questions[start : start + BATCH]
            results = list(pool.map(lambda question: ask_one(question, settings), batch))
            answers = [result for result in results if result]
            if answers:
                save_answers(database, pd.DataFrame(answers))
            answered += len(answers)
            logger.info("Compared %s of %s", answered, len(questions))
    return answered


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings())
