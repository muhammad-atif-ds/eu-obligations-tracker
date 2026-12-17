"""Run the real dbt project on a tiny database."""

import subprocess
import sys

import pandas as pd
import pytest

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
