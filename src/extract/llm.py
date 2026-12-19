"""Ask a local LLM (Ollama) if a sentence creates an obligation, and get the details as JSON."""

import json
import logging
import os
import time

import requests

logger = logging.getLogger(__name__)

# The same categories as the rules and the labels use
ADDRESSEES = ["member_state", "eu_institution", "business", "citizen", "other"]
TYPES = ["reporting", "permit", "record_keeping", "prohibition", "other"]

ATTEMPTS = 3  # tries per sentence
WAITS = [5, 15]  # seconds before the 2nd and 3rd try: long enough for Ollama to restart

# Raise this number when the prompt changes, so saved answers from an older prompt are not reused
PROMPT_VERSION = 2

PROMPT = """You read one sentence from an EU directive and decide whether it creates an obligation.

An obligation is a sentence that requires someone to do something, or not to do something.
These count: duties ("Member States shall report..."), passive duties ("Waste shall be treated..."),
limits ("may be hunted only in..."), and duties of the Commission and other EU bodies.
Requirements on how something must be done also count, even without a named actor:
"The monitoring shall be based on CEN standards", "Action programmes shall take into account...",
"The list shall be determined after...", "The measures shall be adopted in accordance with...".
In short: "shall" or "must" that requires something counts, unless it is one of the cases below.
These do not count: permissions ("Member States may..."), definitions ("'waste' means..."),
edits to a law ("Article 3 shall be replaced by..."), and scope or start dates
("This Directive shall apply...", "shall enter into force...").

If it is an obligation, also give:
- addressee: who must act, according to the words of this sentence only. Do not guess from
  general knowledge. Use "other" when the sentence does not name anyone: "It shall be made public",
  "They shall report", "The list shall be determined" are all "other".
  member_state = Member States and their authorities; eu_institution = the Commission, Council,
  Parliament or an EU agency; business = operators, producers, companies; citizen = people.
- obligation_type: reporting (report, notify, inform, publish, submit), permit (permits, licences,
  authorisations), record_keeping (keep records or registers), prohibition (must not, only),
  or other.
- action: what must be done, in at most 10 words.
- deadline: the time limit as written in the sentence, or null if there is none.

Start with "reason": one short sentence explaining your decision.

Sentence: {sentence}"""

# The answer must have exactly this shape. Ollama makes the model follow it.
SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "is_obligation": {"type": "boolean"},
        "addressee": {"type": "string", "enum": ADDRESSEES},
        "obligation_type": {"type": "string", "enum": TYPES},
        "action": {"type": ["string", "null"]},
        "deadline": {"type": ["string", "null"]},
    },
    "required": ["reason", "is_obligation", "addressee", "obligation_type", "action", "deadline"],
}


class LlmError(Exception):
    """The answer of the LLM cannot be used."""


class OllamaUnreachable(LlmError):
    """Ollama did not answer at all, even after trying again."""


def ollama_url(settings: dict) -> str:
    """The address of Ollama. Inside Docker, OLLAMA_URL points to the ollama container instead."""
    return os.environ.get("OLLAMA_URL", settings["llm"]["url"])


def validate(answer: dict) -> dict:
    """Check the answer against the allowed values. Raise LlmError if it does not fit."""
    if not isinstance(answer.get("is_obligation"), bool):
        raise LlmError(f"is_obligation is not true or false: {answer}")
    if answer.get("addressee") not in ADDRESSEES:
        raise LlmError(f"Unknown addressee: {answer.get('addressee')}")
    if answer.get("obligation_type") not in TYPES:
        raise LlmError(f"Unknown obligation type: {answer.get('obligation_type')}")
    # The model sometimes writes the word "null" instead of leaving the field empty
    for field in ("action", "deadline"):
        if isinstance(answer.get(field), str) and answer[field].strip().lower() in (
            "",
            "null",
            "none",
        ):
            answer[field] = None
    return answer


def chat(prompt: str, schema: dict, settings: dict, context_tokens: int) -> dict:
    """Send one prompt to Ollama and return its JSON answer, plus the time it took.

    Tries again when Ollama fails, and raises OllamaUnreachable if it never answers.
    Used for every question in the project, so all of them get the same retries.
    """
    llm = settings["llm"]
    url = ollama_url(settings)
    request = {
        "model": llm["model"],
        "messages": [{"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "think": False,  # some models first "think" at length; we only want the answer
        "options": {
            "temperature": 0,  # the same question gives the same answer
            "num_ctx": context_tokens,
        },
    }
    start = time.perf_counter()
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = requests.post(
                f"{url}/api/chat", json=request, timeout=llm["timeout_seconds"]
            )
            response.raise_for_status()
            break
        except requests.RequestException as error:
            if attempt < ATTEMPTS:
                # Ollama sometimes fails once and answers the next time
                logger.warning("Ollama failed (attempt %d of %d): %s", attempt, ATTEMPTS, error)
                time.sleep(WAITS[attempt - 1])
                continue
            raise OllamaUnreachable(
                f"Ollama did not answer at {url}. Is it running, and is the model "
                f"'{llm['model']}' downloaded (ollama pull {llm['model']})? Details: {error}"
            ) from error

    try:
        answer = json.loads(response.json()["message"]["content"])
    except (KeyError, ValueError) as error:
        raise LlmError(f"The answer is not valid JSON: {response.text[:200]}") from error
    answer["seconds"] = round(time.perf_counter() - start, 2)
    return answer


def ask(sentence: str, settings: dict) -> dict:
    """Ask if one EU sentence is an obligation. Returns the checked answer and its time."""
    llm = settings["llm"]
    if len(sentence) > llm["max_characters"]:
        raise LlmError(f"The sentence has {len(sentence)} characters, too long for the LLM")
    prompt = PROMPT.format(sentence=sentence)
    return validate(chat(prompt, SCHEMA, settings, llm["context_tokens"]))
