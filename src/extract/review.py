"""Find the test sentences where the rules, the LLM and the label disagree, for a person to check.

The page that shows them is dashboard/review.py. Only these sentences can change the scores: in
all others, the rules, the LLM and the label give the same answer.
"""

from pathlib import Path

import pandas as pd

from src.extract.rules import extract_obligation


def disputed(labels: pd.DataFrame, answers: dict[str, dict]) -> pd.DataFrame:
    """Return the sentences where the rules, the LLM and the label do not all agree.

    answers are the LLM's saved answers, keyed by sentence ID. Columns are added with what the
    rules and the LLM said.
    """
    rows = []
    for sentence in labels.itertuples(index=False):
        rules = extract_obligation(sentence.text)
        llm = (answers.get(sentence.sentence_id) or {}).get("answer") or {}
        rules_says = rules is not None
        llm_says = bool(llm.get("is_obligation"))
        # Keep sentences a person has checked: their answer may now agree with both methods
        if rules_says == llm_says == sentence.is_obligation and not sentence.reviewed_by_human:
            continue
        rows.append(
            {
                **sentence._asdict(),
                "rules_says": rules_says,
                "rules_addressee": (rules or {}).get("addressee"),
                "rules_type": (rules or {}).get("obligation_type"),
                "llm_says": llm_says,
                "llm_addressee": llm.get("addressee"),
                "llm_type": llm.get("obligation_type"),
                "llm_reason": llm.get("reason", "No answer"),
            }
        )
    return pd.DataFrame(rows)


def save_review(
    path: Path, sentence_id: str, is_obligation: bool, addressee: str, kind: str
) -> None:
    """Write a person's answer for one sentence into the label file, and mark it as checked."""
    labels = pd.read_csv(path)
    row = labels["sentence_id"] == sentence_id
    if row.sum() != 1:
        raise ValueError(f"{sentence_id} is not in {path.name} exactly once")
    labels.loc[row, "is_obligation"] = is_obligation
    # Who and what kind only mean something for an obligation, as in the other labels
    labels.loc[row, "addressee"] = addressee if is_obligation else None
    labels.loc[row, "obligation_type"] = kind if is_obligation else None
    labels.loc[row, "reviewed_by_human"] = True
    labels.to_csv(path, index=False, lineterminator="\n")  # the same line endings on every system
