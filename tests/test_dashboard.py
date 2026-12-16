"""Open the dashboard on a tiny database and check the numbers and filters."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.extract.run import find_obligations
from src.load.database import save_table
from src.utils import config

APP = str(Path(__file__).parents[1] / "dashboard" / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch) -> AppTest:
    """The dashboard, connected to a database with two obligations."""
    database = tmp_path / "test.duckdb"
    monkeypatch.setattr(config, "load_settings", lambda: {"paths": {"database": str(database)}})

    acts = {"celex_id": "A", "title": "Law A", "domain": "environment", "url": "http://test"}
    sentences = pd.DataFrame(
        {
            "sentence_id": ["A-0001", "A-0002", "A-0003"],
            "celex_id": "A",
            "article_no": "1",
            "text": [
                "Member States shall report on waste.",
                "The operator shall notify the authority.",
                "Member States may act.",
            ],
            "is_amendment": [False, True, False],
        }
    )
    save_table(database, "silver.acts", pd.DataFrame([acts | {"date_adopted": date(2008, 1, 1)}]))
    save_table(database, "silver.sentences", sentences)
    save_table(database, "gold.obligations", find_obligations(sentences))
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
