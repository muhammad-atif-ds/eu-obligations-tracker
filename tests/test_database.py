"""Check that tables are replaced, not duplicated."""

import pandas as pd

from src.load.database import read_table, save_table


def test_saving_twice_replaces_the_table(tmp_path) -> None:
    database = tmp_path / "test.duckdb"
    for _ in range(2):
        save_table(database, "raw.test", pd.DataFrame({"name": ["a", "b"]}))
    assert read_table(database, "SELECT name FROM raw.test")["name"].tolist() == ["a", "b"]
