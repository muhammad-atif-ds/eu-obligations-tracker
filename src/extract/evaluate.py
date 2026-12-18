"""Compare the rules with the labelled sentences: python -m src.extract.evaluate [dev|test]"""

import sys
from collections.abc import Callable

import pandas as pd

from src.extract.rules import extract_obligation
from src.utils.config import ROOT, load_settings


def evaluate(
    labels: pd.DataFrame, extract: Callable[[str], dict | None] = extract_obligation
) -> dict:
    """Return precision and recall, and how often addressee and type are right.

    extract is the method to score: the rules by default, or another function that returns the
    details of an obligation, or None when the sentence has none.
    """
    found = [extract(text) for text in labels["text"]]
    is_found = pd.Series([f is not None for f in found], index=labels.index)
    is_true = labels["is_obligation"]
    both = is_found & is_true

    details = pd.DataFrame([f or {} for f in found], index=labels.index)[both]
    truth = labels[both]
    return {
        "sentences": len(labels),
        "true_positives": int(both.sum()),
        "false_positives": int((is_found & ~is_true).sum()),
        "false_negatives": int((~is_found & is_true).sum()),
        "precision": both.sum() / is_found.sum(),
        "recall": both.sum() / is_true.sum(),
        "addressee_accuracy": (details["addressee"] == truth["addressee"]).mean(),
        "type_accuracy": (details["obligation_type"] == truth["obligation_type"]).mean(),
    }


def main() -> None:
    """Print the scores for one part of the labelled sentences."""
    split = sys.argv[1] if len(sys.argv) > 1 else "test"
    folder = ROOT / load_settings()["paths"]["labels"]
    labels = pd.read_csv(folder / "labelled_sentences.csv")
    labels = labels[labels["split"] == split]

    print(f"Scores on the {split} sentences")
    for name, value in evaluate(labels).items():
        print(f"  {name:20} {value:.2f}" if isinstance(value, float) else f"  {name:20} {value}")
    reviewed = labels["reviewed_by_human"].sum()
    print(f"  Labels checked by a person: {reviewed} of {len(labels)}")


if __name__ == "__main__":
    main()
