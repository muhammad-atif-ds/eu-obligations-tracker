"""Run the extraction step: python -m src.extract.run

Reads silver.sentences and fills gold.obligations and gold.obligations_per_act.
"""

import logging

import pandas as pd

from src.extract.rules import extract_obligation
from src.load.database import read_table, run_checks, run_sql_file, save_table
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)

# Each query counts wrong rows, so every answer must be 0
CHECKS = {
    "no obligations": "SELECT (count(*) = 0)::INT FROM gold.obligations",
    "duplicate obligations": """
        SELECT count(*) - count(DISTINCT obligation_id) FROM gold.obligations""",
    "obligations without sentence": """
        SELECT count(*) FROM gold.obligations
        WHERE sentence_id NOT IN (SELECT sentence_id FROM silver.sentences)""",
    "summary does not add up": """
        SELECT abs((SELECT count(*) FROM gold.obligations)
                 - (SELECT sum(obligations) FROM gold.obligations_per_act))""",
}


def find_obligations(sentences: pd.DataFrame) -> pd.DataFrame:
    """Apply the rules to every sentence. Returns one row per obligation."""
    rows = []
    for sentence in sentences.itertuples():
        obligation = extract_obligation(sentence.text)
        if obligation:
            rows.append(
                {
                    "obligation_id": f"OB-{sentence.sentence_id}",
                    "sentence_id": sentence.sentence_id,
                    "celex_id": sentence.celex_id,
                    **obligation,
                }
            )
    return pd.DataFrame(rows)


def run(settings: dict) -> None:
    """Find the obligations and save them to DuckDB."""
    database = ROOT / settings["paths"]["database"]
    sentences = read_table(
        database, "SELECT sentence_id, celex_id, text FROM silver.sentences ORDER BY sentence_id"
    )
    save_table(database, "gold.obligations", find_obligations(sentences))
    run_sql_file(database, ROOT / "sql" / "obligations_per_act.sql")
    run_checks(database, CHECKS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings())
