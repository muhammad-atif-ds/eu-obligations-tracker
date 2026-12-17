"""Open the dashboard on a tiny database and check the numbers and filters."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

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
