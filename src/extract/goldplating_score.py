"""Score the gold-plating verdicts on the labelled sample: python -m src.extract.goldplating_score

The sample (data/labels/goldplating_sample.csv) is 40 random Flemish obligations, labelled
before looking at the LLM's answers and not used to tune the prompt.
"""

import logging
from pathlib import Path

import pandas as pd

from src.extract.goldplating import GOES_BEYOND
from src.load.database import read_table
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)


def score(labels: pd.DataFrame, answers: pd.DataFrame) -> dict:
    """Compare the verdicts with the labels. Returns the counts and scores for "goes beyond"."""
    both = labels.merge(answers, on="flemish_obligation_id", how="inner")
    said = both["verdict"].isin(GOES_BEYOND)
    truth = both["label"].isin(GOES_BEYOND)
    flagged, right = int(said.sum()), int((said & truth).sum())
    return {
        "compared": len(both),
        "same_verdict": round(float((both["verdict"] == both["label"]).mean()), 2),
        "flagged": flagged,
        "truly_beyond": int(truth.sum()),
        "precision": round(right / flagged, 2) if flagged else None,
        "recall": round(right / int(truth.sum()), 2) if truth.any() else None,
        "table": pd.crosstab(both["label"], both["verdict"]),
    }


def save_review(path: Path, flemish_obligation_id: str, verdict: str) -> None:
    """Write a person's verdict for one obligation into the sample file, marked as checked."""
    labels = pd.read_csv(path, dtype={"flemish_obligation_id": str})
    row = labels["flemish_obligation_id"] == flemish_obligation_id
    if row.sum() != 1:
        raise ValueError(f"{flemish_obligation_id} is not in {path.name} exactly once")
    labels.loc[row, "label"] = verdict
    labels.loc[row, "reviewed_by_human"] = True
    labels.to_csv(path, index=False, lineterminator="\n")


def main() -> None:
    """Print the scores and the table of labels against verdicts."""
    settings = load_settings()
    labels = pd.read_csv(ROOT / settings["paths"]["labels"] / "goldplating_sample.csv")
    answers = read_table(
        ROOT / settings["paths"]["database"],
        "SELECT flemish_obligation_id, verdict FROM raw.goldplating_answers",
    )
    result = score(labels, answers)
    table = result.pop("table")
    for name, value in result.items():
        print(f"{name:>14}: {value}")
    print("\nRows: label, columns: verdict\n" + table.to_string())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
