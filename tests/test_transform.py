"""Run the real dbt project on a tiny database."""

import subprocess
import sys

import pandas as pd
import pytest

from src.extract.llm_run import save_answers
from src.load.database import read_table, save_table
from src.transform import run as transform
from src.utils.config import ROOT
from tests.small_database import ACT, fill_raw_tables


def test_dbt_builds_the_final_tables(tmp_path) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    empty_act = ACT | {"celex_id": "B", "title": "Law B"}
    save_table(database, "raw.acts", pd.DataFrame([ACT, empty_act]))
    no_duty = read_table(database, "SELECT * FROM raw.sentences WHERE sentence_id = 'A-0003'")
    no_duty[["sentence_id", "celex_id"]] = ["B-0001", "B"]
    all_sentences = pd.concat([read_table(database, "SELECT * FROM raw.sentences"), no_duty])
    save_table(database, "raw.sentences", all_sentences)

    transform.run({"paths": {"database": str(database)}})

    obligations = read_table(database, "SELECT * FROM gold.obligations ORDER BY sentence_id")
    assert obligations["addressee"].tolist() == ["member_state", "business"]
    assert obligations["year_adopted"].tolist() == [2008, 2008]
    per_act = read_table(database, "SELECT * FROM gold.obligations_per_act ORDER BY celex_id")
    assert per_act["obligations"].tolist() == [2, 0]  # a law without obligations still shows

    flags = read_table(database, "SELECT * FROM gold.goldplating_flags")
    assert flags["verdict"].tolist() == ["stricter"]
    assert flags["goes_beyond_eu"].tolist() == [True]
    assert flags["eu_text"].tolist() == ["Member States shall report on waste."]
    assert flags["domain"].tolist() == ["environment"]
    links = read_table(database, "SELECT * FROM gold.directive_flemish_laws")
    assert links[["celex_id", "codex_id"]].values.tolist() == [["A", 7]]


def test_dbt_stops_on_bad_data(tmp_path) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    rows = read_table(database, "SELECT * FROM raw.obligations")
    save_table(database, "raw.obligations", pd.concat([rows, rows]))  # every ID appears twice
    with pytest.raises(RuntimeError, match="dbt build failed"):
        transform.run({"paths": {"database": str(database)}})


def test_loading_the_pipeline_does_not_load_dbt() -> None:
    """dbt changes the logging settings, so it may only be loaded when its step starts."""
    code = "import sys, main; sys.exit('dbt.cli.main' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0


def test_the_llm_answer_is_joined_only_for_the_current_text(tmp_path) -> None:
    database = tmp_path / "test.duckdb"
    fill_raw_tables(database)
    answer = {
        "model": "fake",
        "prompt_version": 2,
        "is_obligation": False,
        "addressee": "other",
        "obligation_type": "other",
        "action": None,
        "deadline": None,
        "reason": "A notification rule, not a duty.",
        "seconds": 1.0,
        "answered_at": pd.Timestamp("2026-01-01"),
    }
    answers = pd.DataFrame(
        [
            answer | {"sentence_id": "A-0001", "text": "Member States shall report on waste."},
            answer | {"sentence_id": "A-0002", "text": "An older text of this sentence."},
        ]
    )
    save_answers(database, answers)

    transform.run({"paths": {"database": str(database)}})

    obligations = read_table(database, "SELECT * FROM gold.obligations ORDER BY sentence_id")
    assert obligations["llm_reason"][0] == "A notification rule, not a duty."
    assert not obligations["llm_is_obligation"][0]  # rejected by the LLM, but kept and marked
    assert pd.isna(obligations["llm_reason"][1])  # the answer was for an older text
