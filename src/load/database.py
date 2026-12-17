"""Write tables to DuckDB and read them."""

import logging
from pathlib import Path

import duckdb
import pandas as pd

logger = logging.getLogger(__name__)


def save_table(database: Path, table: str, rows: pd.DataFrame) -> None:
    """Replace a table, such as "raw.acts", with these rows. Safe to run again."""
    schema = table.split(".")[0]
    with duckdb.connect(str(database)) as connection:
        connection.register("new_rows", rows)
        connection.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        connection.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM new_rows")
    logger.info("Saved %s rows to %s", len(rows), table)


def read_table(database: Path, query: str) -> pd.DataFrame:
    """Run a SELECT query and return the result."""
    with duckdb.connect(str(database), read_only=True) as connection:
        return connection.execute(query).df()
