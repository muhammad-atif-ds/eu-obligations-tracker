"""Check that tables are replaced, not duplicated, and that the checks catch problems."""

import pandas as pd
import pytest

from src.load.database import read_table, run_checks, save_table

CHECKS = {"empty names": "SELECT count(*) FROM silver.test WHERE name = ''"}


def test_saving_twice_replaces_the_table(tmp_path) -> None:
    database = tmp_path / "test.duckdb"
    for _ in range(2):
        save_table(database, "silver.test", pd.DataFrame({"name": ["a", "b"]}))
    assert read_table(database, "SELECT name FROM silver.test")["name"].tolist() == ["a", "b"]


def test_checks_pass_on_good_data_and_fail_on_bad_data(tmp_path) -> None:
    database = tmp_path / "test.duckdb"
    save_table(database, "silver.test", pd.DataFrame({"name": ["a"]}))
    run_checks(database, CHECKS)

    save_table(database, "silver.test", pd.DataFrame({"name": ["a", ""]}))
    with pytest.raises(ValueError, match=r"empty names \(1\)"):
        run_checks(database, CHECKS)
