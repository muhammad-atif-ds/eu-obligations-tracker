"""Check the gold-plating step without Ollama: the LLM and the embeddings are faked."""

import numpy as np
import pandas as pd
import pytest

from src.extract import goldplating
from src.extract.goldplating_score import save_review, score
from src.utils.config import load_settings

FACTS = {
    "reason": "test", "creates_duty": True, "addressee": "business", "same_subject": 1,
    "flemish_rule": "10 days", "eu_rule": "30 days", "comparison": "flemish_asks_more",
}  # fmt: skip


def test_the_verdict_follows_from_the_facts() -> None:
    def decide(similarity=0.8, **changes):
        return goldplating.decide({**FACTS, **changes}, similarity, 0.65)

    assert decide() == "stricter"
    assert decide(similarity=0.6) == "implements"  # the two sentences are not close enough
    assert decide(eu_rule="null") == "implements"  # "stricter" needs both rules
    assert decide(comparison="same") == "implements"
    assert decide(same_subject=0) == "extra"
    assert decide(addressee="government") == "government_task"
    assert decide(creates_duty=False) == "not_an_obligation"


QUESTION = {
    "flemish_obligation_id": "FO-7-00001",
    "text": "De exploitant moet binnen 10 dagen melden.",
    "law_title": "Besluit",
    "celex_ids": ["A"],
    "eu_sentence_ids": ["A-0001", "A-0002"],
    "similarities": [0.8, 0.5],
    "eu_texts": ["The operator shall report within 30 days.", "Member States shall act."],
}


def test_an_answer_is_saved_with_its_verdict(monkeypatch) -> None:
    monkeypatch.setattr(goldplating, "chat", lambda *args: {**FACTS, "seconds": 1.0})
    row = goldplating.ask_one(QUESTION, load_settings())
    assert row["verdict"] == "stricter"
    assert row["eu_match_sentence_id"] == "A-0001"
    assert row["eu_sentence_ids"] == "A-0001,A-0002"


def test_a_number_that_points_nowhere_means_no_match(monkeypatch) -> None:
    answer = {**FACTS, "same_subject": 9, "seconds": 1.0}
    monkeypatch.setattr(goldplating, "chat", lambda *args: answer)
    row = goldplating.ask_one(QUESTION, load_settings())
    assert row["eu_match_sentence_id"] is None
    assert row["verdict"] == "extra"


def test_ollama_down_stops_the_step(monkeypatch) -> None:
    def down(*args):
        raise goldplating.OllamaUnreachable("down")

    monkeypatch.setattr(goldplating, "chat", down)
    with pytest.raises(goldplating.OllamaUnreachable):
        goldplating.ask_one(QUESTION, load_settings())


def test_matches_only_come_from_the_laws_own_directives(monkeypatch) -> None:
    vectors = {"vlaams": [1.0, 0.0], "close": [0.9, 0.1], "far": [0.0, 1.0], "other": [1.0, 0.0]}

    def fake_embeddings(texts, database, settings):
        matrix = np.array([vectors[text] for text in texts], dtype=np.float32)
        return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)

    monkeypatch.setattr(goldplating, "embeddings_for", fake_embeddings)
    flemish = pd.DataFrame({"flemish_obligation_id": ["F1"], "text": ["vlaams"], "celex_id": ["A"]})
    eu = pd.DataFrame({"sentence_id": ["A-1", "A-2", "B-1"], "celex_id": ["A", "A", "B"],
                       "text": ["far", "close", "other"]})  # fmt: skip
    matches = goldplating.closest_eu_sentences(flemish, eu, None, load_settings())
    # B-1 has the same meaning, but belongs to another directive
    assert matches["sentence_id"].tolist() == ["A-2", "A-1"]
    assert matches["rank"].tolist() == [1, 2]


def test_the_score_counts_gold_plating_flags() -> None:
    labels = pd.DataFrame({"flemish_obligation_id": ["1", "2", "3", "4"],
                           "label": ["extra", "implements", "stricter", "implements"]})  # fmt: skip
    answers = pd.DataFrame({"flemish_obligation_id": ["1", "2", "3", "4"],
                            "verdict": ["extra", "extra", "implements", "implements"]})  # fmt: skip
    result = score(labels, answers)
    assert (result["flagged"], result["truly_beyond"]) == (2, 2)
    assert (result["precision"], result["recall"]) == (0.5, 0.5)
    assert result["same_verdict"] == 0.5


def test_a_persons_verdict_replaces_the_label(tmp_path) -> None:
    path = tmp_path / "sample.csv"
    sample = pd.DataFrame({"flemish_obligation_id": ["1", "2"], "label": ["extra", "implements"],
                           "labelled_by": "claude", "reviewed_by_human": False})  # fmt: skip
    sample.to_csv(path, index=False)
    save_review(path, "2", "stricter")
    saved = pd.read_csv(path, dtype={"flemish_obligation_id": str}).set_index(
        "flemish_obligation_id"
    )
    assert saved.loc["2", "label"] == "stricter"
    assert saved.loc["2", "reviewed_by_human"]
    assert not saved.loc["1", "reviewed_by_human"]  # the other one is untouched


def test_the_review_page_shows_the_sample(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    from src.transform import run as transform
    from src.utils import config
    from tests.small_database import fill_raw_tables

    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    transform.run({"paths": {"database": str(database)}})
    (tmp_path / "labels").mkdir()
    pd.DataFrame({"flemish_obligation_id": ["FO-7-00001"], "text": ["De exploitant moet melden."],
                  "label": ["stricter"], "labelled_by": "claude", "reviewed_by_human": False}
                 ).to_csv(tmp_path / "labels" / "goldplating_sample.csv", index=False)  # fmt: skip
    settings = load_settings()
    settings["paths"] = {"database": str(database), "labels": str(tmp_path / "labels")}
    monkeypatch.setattr(config, "load_settings", lambda: settings)
    page = str(Path(__file__).parents[1] / "dashboard" / "review_goldplating.py")
    app = AppTest.from_file(page, default_timeout=30).run()
    assert not app.exception
    assert any("**The LLM:** Stricter than the EU" in text.value for text in app.markdown)
    app.radio[0].set_value("Implements the EU rule")
    app.button[0].click().run()
    saved = pd.read_csv(tmp_path / "labels" / "goldplating_sample.csv")
    assert saved["label"].tolist() == ["implements"]
