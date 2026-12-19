"""Open the dashboard on a tiny database and check the numbers and filters."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.extract import llm
from src.transform import run as transform
from src.utils import config
from tests.small_database import fill_raw_tables

APP = str(Path(__file__).parents[1] / "dashboard" / "app.py")


@pytest.fixture(scope="module")
def database(tmp_path_factory) -> Path:
    """A tiny database with two obligations, built by dbt."""
    path = tmp_path_factory.mktemp("dashboard") / "test.duckdb"
    fill_raw_tables(path)
    transform.run({"paths": {"database": str(path)}})
    return path


@pytest.fixture
def app(database, monkeypatch) -> AppTest:
    """The dashboard, connected to the tiny database."""
    monkeypatch.setattr(config, "load_settings", lambda: {"paths": {"database": str(database)}})
    return AppTest.from_file(APP, default_timeout=30)


def test_dashboard_shows_all_obligations(app) -> None:
    app.run()
    assert not app.exception
    assert app.metric[0].value == "2"


def test_filters_change_the_numbers(app) -> None:
    app.run()
    app.text_input[0].set_value("waste").run()
    assert app.metric[0].value == "1"
    app.text_input[0].set_value("").run()
    app.toggle[0].set_value(False).run()
    assert app.metric[0].value == "1"


def test_message_when_nothing_matches(app) -> None:
    app.run()
    app.text_input[0].set_value("no such word").run()
    assert not app.exception
    assert "No obligations match" in app.info[0].value


def test_message_when_there_is_no_data(tmp_path, monkeypatch) -> None:
    missing = {"paths": {"database": str(tmp_path / "missing.duckdb")}}
    monkeypatch.setattr(config, "load_settings", lambda: missing)
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert "Run `python main.py` first" in app.error[0].value


def test_llm_check_filter(app) -> None:
    app.run()
    assert app.metric[1].value == "0"  # the tiny database has no LLM answers yet
    app.multiselect[3].set_value(["Not checked yet"]).run()
    assert app.metric[0].value == "2"
    app.multiselect[3].set_value(["Confirmed"]).run()
    assert "No obligations match" in app.info[0].value


def test_try_box_shows_rules_and_llm(app, database, monkeypatch) -> None:
    settings = {
        "paths": {"database": str(database)},
        "llm": {"enabled": True, "model": "fake-model"},
    }
    monkeypatch.setattr(config, "load_settings", lambda: settings)
    answer = {
        "reason": "Member States must report.",
        "is_obligation": True,
        "addressee": "member_state",
        "obligation_type": "reporting",
        "action": "report on progress",
        "deadline": "by 31 March 2027",
        "seconds": 0.5,
    }
    monkeypatch.setattr(llm, "ask", lambda sentence, settings: answer)
    app.run()
    app.button[0].click().run()
    assert not app.exception
    assert [box.value for box in app.success] == ["An obligation", "An obligation"]
    assert "Member States must report." in app.caption[-1].value


def test_try_box_without_llm(app) -> None:
    app.run()
    app.button[0].click().run()
    assert "switched off" in app.warning[0].value


def test_flanders_tab_drills_down_to_the_obligation(app) -> None:
    app.run()
    assert not app.exception
    # The first five numbers are on the EU tab, the next four on the Flanders tab
    assert [metric.value for metric in app.metric[5:9]] == ["1", "1", "1", "1"]
    tables = [table.value for table in app.dataframe]
    assert tables[-2]["law_title"].tolist() == ["betreffende afval"]
    assert tables[-1]["verdict"].tolist() == ["Stricter than the EU"]
