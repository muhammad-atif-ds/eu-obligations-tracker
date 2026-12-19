"""Check the obligation rules on short example sentences."""

import pandas as pd
import pytest

from src.extract.compare import compare
from src.extract.evaluate import evaluate
from src.extract.rules import extract_obligation
from src.extract.run import find_obligations


@pytest.mark.parametrize(
    "text",
    [
        "Member States may set stricter rules.",
        "‘waste’ means any substance which the holder must discard;",
        "Article 3 shall be replaced by the following:",
        "This Directive shall enter into force on the day of its publication.",
        "Paragraph 1 shall not apply to small plants.",
        "Operators shall not be required to pay.",
        "The Commission shall be assisted by a committee.",
    ],
)
def test_sentences_without_an_obligation(text: str) -> None:
    assert extract_obligation(text) is None


@pytest.mark.parametrize(
    ("text", "addressee", "obligation_type"),
    [
        ("Member States shall ensure that water is clean.", "member_state", "other"),
        ("The Commission shall publish a summary.", "eu_institution", "reporting"),
        ("The operator must notify the competent authority.", "business", "reporting"),
        ("Where a company fails, Member States shall act.", "member_state", "other"),
        ("Plans shall be assessed by the competent authority.", "member_state", "other"),
        ("Waste shall be treated before landfill.", "other", "other"),
        ("Member States shall not grant exemptions.", "member_state", "prohibition"),
        ("These species may be hunted only in winter.", "other", "prohibition"),
        ("Operators shall keep records of all waste.", "business", "record_keeping"),
        ("Operators shall be required to pay.", "other", "other"),
        ("They shall apply those provisions from 1 January 2013.", "other", "other"),
    ],
)
def test_addressee_and_type(text: str, addressee: str, obligation_type: str) -> None:
    obligation = extract_obligation(text)
    assert obligation is not None
    assert (obligation["addressee"], obligation["obligation_type"]) == (addressee, obligation_type)


@pytest.mark.parametrize(
    ("text", "deadline"),
    [
        ("By 31 March 2010, Member States shall report.", "By 31 March 2010"),
        ("Operators shall report within 30 days.", "within 30 days"),
        ("The operator shall notify within 48 hours.", "within 48 hours"),
        ("Plants shall not run for more than 1 500 operating hours.", None),
        ("Plans shall be reviewed at least every five years.", "at least every five years"),
        ("Member States shall report.", None),
    ],
)
def test_deadline(text: str, deadline: str | None) -> None:
    assert extract_obligation(text)["deadline_text"] == deadline


def test_find_obligations_keeps_only_obligations() -> None:
    sentences = pd.DataFrame(
        {
            "sentence_id": ["A-0001", "A-0002"],
            "celex_id": ["A", "A"],
            "text": ["Member States may act.", "Member States shall act."],
        }
    )
    assert find_obligations(sentences)["obligation_id"].tolist() == ["OB-A-0002"]


def test_evaluate_counts_errors() -> None:
    labels = pd.DataFrame(
        {
            "text": ["Member States shall act.", "Member States shall act.", "Nothing here."],
            "is_obligation": [True, False, True],
            "addressee": ["member_state", None, "other"],
            "obligation_type": ["other", None, "other"],
        }
    )
    scores = evaluate(labels)
    assert (scores["precision"], scores["recall"]) == (0.5, 0.5)
    assert scores["addressee_accuracy"] == 1


def test_compare_scores_rules_with_and_without_the_llm() -> None:
    labels = pd.DataFrame(
        {
            "text": [
                "Member States shall report on waste.",  # a duty: rules and LLM agree
                "Article 3 shall be replaced by the following.",  # an edit to a law: no duty
                "The operator shall notify the authority.",  # a duty, but the LLM says no
            ],
            "is_obligation": [True, False, True],
            "addressee": ["member_state", "other", "business"],
            "obligation_type": ["reporting", "other", "reporting"],
        }
    )
    yes = {"is_obligation": True, "addressee": "member_state", "obligation_type": "reporting"}
    answers = {
        labels["text"][0]: yes,
        labels["text"][1]: None,  # no answer: counts as "no"
        labels["text"][2]: yes | {"is_obligation": False},
    }
    scores = compare(labels, answers)
    assert scores.loc["Rules only", "recall"] == 1
    assert scores.loc["Rules + LLM check", "false_negatives"] == 1  # the LLM threw one away
    assert scores.loc["LLM alone", "true_positives"] == 1
