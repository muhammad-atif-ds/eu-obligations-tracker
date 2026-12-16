"""Write tables to DuckDB and check them."""

import logging
from pathlib import Path

import duckdb
import pandas as pd

logger = logging.getLogger(__name__)


def save_table(database: Path, table: str, rows: pd.DataFrame) -> None:
    """Replace a table, such as "silver.acts", with these rows. Safe to run again."""
    schema = table.split(".")[0]
    with duckdb.connect(str(database)) as connection:
        connection.register("new_rows", rows)
        connection.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        connection.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM new_rows")
    logger.info("Saved %s rows to %s", len(rows), table)


def run_sql_file(database: Path, sql_file: Path) -> None:
    """Run a file from the sql/ folder."""
    with duckdb.connect(str(database)) as connection:
        connection.execute(sql_file.read_text(encoding="utf-8"))
    logger.info("Ran %s", sql_file.name)


def read_table(database: Path, query: str) -> pd.DataFrame:
    """Run a SELECT query and return the result."""
    with duckdb.connect(str(database), read_only=True) as connection:
        return connection.execute(query).df()


def run_checks(database: Path, checks: dict[str, str]) -> None:
    """Run quality checks. Each check is a query that counts wrong rows, so it must return 0."""
    problems = []
    with duckdb.connect(str(database), read_only=True) as connection:
        for name, query in checks.items():
            wrong_rows = connection.execute(query).fetchone()[0]
            if wrong_rows:
                problems.append(f"{name} ({wrong_rows})")
    if problems:
        raise ValueError("Data checks failed: " + ", ".join(problems))
    logger.info("All %s data checks passed", len(checks))
