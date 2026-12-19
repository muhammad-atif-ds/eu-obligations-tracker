"""The LLM step, with a fake LLM instead of Ollama."""

import pytest

from src.extract import llm_run
from src.extract.llm import LlmError, OllamaUnreachable
from src.load.database import read_table, save_table
from tests.small_database import fill_raw_tables


def settings_for(database, enabled: bool = True) -> dict:
    return {
        "paths": {"database": str(database)},
        "llm": {"enabled": enabled, "model": "fake", "workers": 2},
    }


@pytest.fixture
def questions(monkeypatch) -> list[str]:
    """Replace Ollama by a fake that says yes to everything, and remember what it was asked."""
    asked = []

    def fake_ask(sentence: str, settings: dict) -> dict:
        asked.append(sentence)
        return {
            "reason": "It is a duty.",
            "is_obligation": True,
            "addressee": "member_state",
            "obligation_type": "reporting",
            "action": "report",
            "deadline": None,
            "seconds": 0.1,
        }

    monkeypatch.setattr(llm_run, "ask", fake_ask)
    return asked


def answers(database):
    return read_table(database, "SELECT * FROM raw.llm_answers ORDER BY sentence_id")


def test_only_the_rules_obligations_are_asked(tmp_path, questions) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)  # 3 sentences, of which the rules see 2 as obligations
    assert llm_run.run(settings_for(database)) == 2
    assert sorted(questions) == [
        "Member States shall report on waste.",
        "The operator shall notify the authority.",
    ]
    assert answers(database)["reason"].tolist() == ["It is a duty.", "It is a duty."]


def test_saved_answers_are_not_asked_again(tmp_path, questions) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    llm_run.run(settings_for(database))
    questions.clear()
    assert llm_run.run(settings_for(database)) == 0
    assert questions == []


def test_a_changed_sentence_or_model_is_asked_again(tmp_path, questions) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    llm_run.run(settings_for(database))
    sentences = read_table(database, "SELECT * FROM raw.sentences")
    sentences.loc[0, "text"] = "Member States shall report on waste every year."
    save_table(database, "raw.sentences", sentences)
    questions.clear()

    assert llm_run.run(settings_for(database)) == 1
    assert questions == ["Member States shall report on waste every year."]
    assert len(answers(database)) == 2  # the old answer was replaced, not added

    other_model = settings_for(database)
    other_model["llm"]["model"] = "another-model"
    assert llm_run.run(other_model) == 2


def test_switched_off_asks_nothing_but_creates_the_table(tmp_path, questions) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    assert llm_run.run(settings_for(database, enabled=False)) == 0
    assert questions == []
    assert answers(database).empty


def test_one_bad_answer_is_skipped_and_asked_next_time(tmp_path, questions, monkeypatch) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    good_ask = llm_run.ask

    def sometimes_bad(sentence: str, settings: dict) -> dict:
        if "operator" in sentence:
            raise LlmError("Unknown addressee: robot")
        return good_ask(sentence, settings)

    monkeypatch.setattr(llm_run, "ask", sometimes_bad)
    assert llm_run.run(settings_for(database)) == 1

    monkeypatch.setattr(llm_run, "ask", good_ask)
    assert llm_run.run(settings_for(database)) == 1  # only the skipped sentence
    assert len(answers(database)) == 2


def test_the_step_stops_when_ollama_is_down(tmp_path, monkeypatch) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)

    def down(sentence: str, settings: dict) -> dict:
        raise OllamaUnreachable("Ollama did not answer")

    monkeypatch.setattr(llm_run, "ask", down)
    with pytest.raises(OllamaUnreachable):
        llm_run.run(settings_for(database))
