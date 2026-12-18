"""Try a local LLM on the dev sentences: python -m src.extract.try_llm MODEL [LIMIT]

Prints the scores next to those of the rules, and the speed. Every answer is saved in
data/llm_trials/, so I can read why the model decided what it did.
Only the dev sentences are used: the test sentences stay unseen until the final comparison.
"""

import json
import logging
import sys

import pandas as pd

from src.extract.evaluate import evaluate
from src.extract.llm import PROMPT_VERSION, ask
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)


def try_model(model: str, limit: int | None = None) -> None:
    """Ask the model about each dev sentence, then print the scores and the speed."""
    settings = load_settings()
    settings["llm"]["model"] = model
    labels = pd.read_csv(ROOT / settings["paths"]["labels"] / "labelled_sentences.csv")
    labels = labels[labels["split"] == "dev"].head(limit)

    # One answer per sentence ID, saved as soon as it arrives. A stopped run continues where it
    # left off. (The same text can appear in two directives, so the ID is the key, not the text.)
    folder = ROOT / "data" / "llm_trials"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{model.replace(':', '_')}_prompt{PROMPT_VERSION}_dev.jsonl"
    answers = {}
    if file.exists():
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            answers[row.pop("sentence_id")] = row
    with file.open("a", encoding="utf-8") as output:
        for number, (sentence_id, text) in enumerate(zip(labels["sentence_id"], labels["text"]), 1):
            if sentence_id not in answers:
                answers[sentence_id] = ask(text, settings)
                output.write(
                    json.dumps({"sentence_id": sentence_id, **answers[sentence_id]}) + "\n"
                )
            if number % 25 == 0:
                logger.info("%s: %d of %d sentences", model, number, len(labels))

    by_text = {text: answers[sid] for sid, text in zip(labels["sentence_id"], labels["text"])}

    def llm_extract(text: str) -> dict | None:
        return by_text[text] if by_text[text]["is_obligation"] else None

    saved = labels[["sentence_id", "is_obligation", "addressee", "obligation_type", "text"]].copy()
    found = pd.DataFrame([answers[sid] for sid in labels["sentence_id"]], index=labels.index)
    saved = saved.join(found.add_prefix("llm_"))
    saved.to_csv(file.with_suffix(".csv"), index=False)

    seconds = saved["llm_seconds"]
    print(f"\n{model}, prompt version {PROMPT_VERSION}, {len(labels)} dev sentences")
    print(f"{'':20} {'rules':>8} {'llm':>8}")
    rules, llm = evaluate(labels), evaluate(labels, llm_extract)
    for name in [
        "precision",
        "recall",
        "addressee_accuracy",
        "type_accuracy",
        "false_positives",
        "false_negatives",
    ]:
        print(f"  {name:18} {rules[name]:8.2f} {llm[name]:8.2f}")
    print(f"  seconds per sentence: median {seconds.median():.2f}, max {seconds.max():.2f}")
    print(f"  answers saved in {file.with_suffix('.csv').relative_to(ROOT)}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m src.extract.try_llm MODEL [LIMIT]")
    try_model(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
