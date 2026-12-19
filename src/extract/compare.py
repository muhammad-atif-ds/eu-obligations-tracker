"""Compare rules only with rules + LLM: python -m src.extract.compare [dev|test]

By default it uses the 100 test sentences, which were never used to write the rules or the prompt.
Four methods are scored:
- rules only
- rules + LLM check: the rules find the sentence, the LLM must agree; the rules give the details
- rules + LLM details: the same, but who must act and the type come from the LLM
- LLM alone: the LLM reads every sentence, without the rules (to see what the rules add)

The LLM's answers are saved in data/llm_trials/, so running it again (for example after a person
has checked the labels) takes seconds.
"""

import json
import logging
import sys
from pathlib import Path

import pandas as pd

from src.extract.evaluate import evaluate
from src.extract.llm import PROMPT_VERSION, LlmError, ask
from src.extract.rules import extract_obligation
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)


def answers_file(settings: dict, split: str) -> Path:
    """The file with the LLM's saved answers for one part of the labelled sentences."""
    model = settings["llm"]["model"].replace(":", "_")
    return ROOT / "data" / "llm_trials" / f"{model}_prompt{PROMPT_VERSION}_{split}.jsonl"


def read_saved_answers(path: Path) -> dict[str, dict]:
    """The saved answers, keyed by sentence ID. Empty if there are none yet."""
    if not path.exists():
        return {}
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return {row["sentence_id"]: row for row in rows}


def llm_answers(labels: pd.DataFrame, settings: dict, split: str) -> dict[str, dict | None]:
    """Ask the LLM about every labelled sentence, reusing saved answers. Keyed by the text."""
    path = answers_file(settings, split)
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = read_saved_answers(path)

    with path.open("a", encoding="utf-8") as file:
        for sentence in labels.itertuples():
            if sentence.sentence_id in saved:
                continue
            try:
                answer = ask(sentence.text, settings)
            except LlmError as error:  # for example a sentence too long for the model
                logger.warning("No answer for %s: %s", sentence.sentence_id, error)
                answer = None
            row = {"sentence_id": sentence.sentence_id, "answer": answer}
            file.write(json.dumps(row) + "\n")
            saved[sentence.sentence_id] = row
    return {text: saved[sid]["answer"] for sid, text in zip(labels["sentence_id"], labels["text"])}


def methods(answers: dict[str, dict | None]) -> dict:
    """The four methods, each a function: sentence -> details of the obligation, or None."""

    def llm_says_yes(text: str) -> bool:
        return bool(answers[text] and answers[text]["is_obligation"])

    def rules_and_llm_check(text: str) -> dict | None:
        found = extract_obligation(text)
        return found if found and llm_says_yes(text) else None

    def rules_and_llm_details(text: str) -> dict | None:
        return answers[text] if rules_and_llm_check(text) else None

    def llm_alone(text: str) -> dict | None:
        return answers[text] if llm_says_yes(text) else None

    return {
        "Rules only": extract_obligation,
        "Rules + LLM check": rules_and_llm_check,
        "Rules + LLM details": rules_and_llm_details,
        "LLM alone": llm_alone,
    }


def compare(labels: pd.DataFrame, answers: dict[str, dict | None]) -> pd.DataFrame:
    """Score every method on the labels. One row per method."""
    rows = {name: evaluate(labels, method) for name, method in methods(answers).items()}
    return pd.DataFrame(rows).T


def main() -> None:
    """Print the comparison as a Markdown table."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    split = sys.argv[1] if len(sys.argv) > 1 else "test"
    settings = load_settings()
    labels = pd.read_csv(ROOT / settings["paths"]["labels"] / "labelled_sentences.csv")
    labels = labels[labels["split"] == split]

    scores = compare(labels, llm_answers(labels, settings, split))
    columns = ["precision", "recall", "addressee_accuracy", "type_accuracy"]
    columns += ["false_positives", "false_negatives"]
    table = scores[columns].astype(float).round(2)
    print(f"Scores on the {len(labels)} {split} sentences, model {settings['llm']['model']}")
    print(table.to_string())
    reviewed = int(labels["reviewed_by_human"].sum())
    print(f"Labels checked by a person: {reviewed} of {len(labels)}")


if __name__ == "__main__":
    main()
