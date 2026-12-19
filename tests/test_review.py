"""The search for disputed test sentences, and saving a person's answer."""

import pandas as pd

from src.extract.review import disputed, save_review

LABELS = pd.DataFrame(
    {
        "sentence_id": ["A-1", "A-2", "A-3"],
        "split": "test",
        "is_obligation": [True, True, False],
        "addressee": ["member_state", "business", None],
        "obligation_type": ["reporting", "other", None],
        "labelled_by": "claude",
        "reviewed_by_human": False,
        "text": [
            "Member States shall report on waste.",  # all three agree
            "The operator shall notify the authority.",  # the LLM says no
            "Member States may act.",  # all three agree
        ],
    }
)


def answer(is_obligation: bool) -> dict:
    return {"answer": {"is_obligation": is_obligation, "reason": "Because.", "addressee": "other"}}


def test_only_sentences_with_a_disagreement_are_shown() -> None:
    answers = {"A-1": answer(True), "A-2": answer(False), "A-3": answer(False)}
    found = disputed(LABELS, answers)
    assert found["sentence_id"].tolist() == ["A-2"]
    assert found["rules_says"].tolist() == [True]
    assert found["llm_reason"].tolist() == ["Because."]


def test_saving_an_answer_marks_it_as_checked(tmp_path) -> None:
    path = tmp_path / "labels.csv"
    LABELS.to_csv(path, index=False)
    save_review(path, "A-2", False, "business", "other")
    saved = pd.read_csv(path).set_index("sentence_id")
    assert not saved.loc["A-2", "is_obligation"]
    assert saved.loc["A-2", "reviewed_by_human"]
    assert pd.isna(saved.loc["A-2", "addressee"])  # no addressee for a non-obligation
    assert not saved.loc["A-1", "reviewed_by_human"]  # the others are untouched


def test_a_checked_sentence_stays_on_the_list() -> None:
    labels = LABELS.copy()
    labels.loc[0, "reviewed_by_human"] = True
    answers = {"A-1": answer(True), "A-2": answer(True), "A-3": answer(False)}
    assert disputed(labels, answers)["sentence_id"].tolist() == ["A-1"]
