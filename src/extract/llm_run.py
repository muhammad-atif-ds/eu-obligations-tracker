"""Check the rules' obligations with the local LLM: python -m src.extract.llm_run

For every sentence the rules see as an obligation, ask the LLM whether it really is one, and
for the details (who, what kind, the action, the deadline and a short reason).

The answers are saved in raw.llm_answers. Unlike the other raw tables, this table is never
cleared: a sentence is only asked again when its text, the model or the prompt version changes.
So the first run is long, and later runs only ask about new sentences.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pandas as pd

from src.extract.llm import PROMPT_VERSION, LlmError, OllamaUnreachable, ask
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)

BATCH = 50  # answers are saved after every batch, so a stopped run loses little

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS raw.llm_answers (
    sentence_id VARCHAR PRIMARY KEY,
    text VARCHAR,
    model VARCHAR,
    prompt_version INTEGER,
    is_obligation BOOLEAN,
    addressee VARCHAR,
    obligation_type VARCHAR,
    action VARCHAR,
    deadline VARCHAR,
    reason VARCHAR,
    seconds DOUBLE,
    answered_at TIMESTAMP
)
"""

# Sentences the rules found that have no usable saved answer yet
TO_ASK = """
SELECT sentences.sentence_id, sentences.text
FROM raw.obligations AS obligations
INNER JOIN raw.sentences AS sentences USING (sentence_id)
LEFT JOIN raw.llm_answers AS answers
    ON answers.sentence_id = sentences.sentence_id
    AND answers.text = sentences.text
    AND answers.model = ?
    AND answers.prompt_version = ?
WHERE answers.sentence_id IS NULL
ORDER BY sentences.sentence_id
"""


def create_answer_table(database: Path) -> None:
    """Create raw.llm_answers if it does not exist yet. dbt reads it, even when it is empty."""
    with duckdb.connect(str(database)) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS raw")
        connection.execute(CREATE_TABLE)


def sentences_to_ask(database: Path, model: str) -> pd.DataFrame:
    """Return the sentences that still need an answer from this model and prompt."""
    with duckdb.connect(str(database), read_only=True) as connection:
        return connection.execute(TO_ASK, [model, PROMPT_VERSION]).df()


def save_answers(database: Path, answers: pd.DataFrame) -> None:
    """Add answers, replacing any older answer for the same sentence."""
    with duckdb.connect(str(database)) as connection:
        connection.register("new_answers", answers)
        connection.execute(
            "DELETE FROM raw.llm_answers WHERE sentence_id IN (SELECT sentence_id FROM new_answers)"
        )
        connection.execute(
            "INSERT INTO raw.llm_answers BY NAME SELECT * FROM new_answers"  # match by column name
        )


def ask_one(sentence_id: str, text: str, settings: dict) -> dict | None:
    """Ask about one sentence. Returns None if its answer could not be used."""
    try:
        answer = ask(text, settings)
    except OllamaUnreachable:
        raise  # stop the whole step: no other sentence will get an answer either
    except LlmError as error:
        # One unusable answer: skip this sentence. It is asked again in the next run.
        logger.warning("No usable answer for %s: %s", sentence_id, error)
        return None
    return {
        "sentence_id": sentence_id,
        "text": text,
        "model": settings["llm"]["model"],
        "prompt_version": PROMPT_VERSION,
        "is_obligation": answer["is_obligation"],
        "addressee": answer["addressee"],
        "obligation_type": answer["obligation_type"],
        "action": answer["action"],
        "deadline": answer["deadline"],
        "reason": answer["reason"],
        "seconds": answer["seconds"],
        "answered_at": pd.Timestamp.now("UTC").tz_localize(None),
    }


def run(settings: dict) -> int:
    """Ask the LLM about every sentence without a saved answer. Returns how many were answered."""
    database = ROOT / settings["paths"]["database"]
    create_answer_table(database)
    llm = settings["llm"]
    if not llm["enabled"]:
        logger.info("The LLM step is switched off in settings.yaml, so only the rules are used")
        return 0

    todo = sentences_to_ask(database, llm["model"])
    logger.info(
        "%s sentences to ask %s about (%s workers)", len(todo), llm["model"], llm["workers"]
    )
    answered = 0
    with ThreadPoolExecutor(max_workers=llm["workers"]) as pool:
        for start in range(0, len(todo), BATCH):
            batch = todo.iloc[start : start + BATCH]
            results = list(
                pool.map(lambda row: ask_one(row[0], row[1], settings), batch.itertuples(False))
            )
            answers = [result for result in results if result]
            if answers:
                save_answers(database, pd.DataFrame(answers))
            answered += len(answers)
            logger.info("Answered %s of %s sentences", answered, len(todo))
    return answered


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings())
