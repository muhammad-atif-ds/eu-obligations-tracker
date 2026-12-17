"""Run the extraction step: python -m src.extract.run

Reads raw.sentences and fills raw.obligations.
"""

import logging

import pandas as pd

from src.extract.rules import extract_obligation
from src.load.database import read_table, save_table
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)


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
        database, "SELECT sentence_id, celex_id, text FROM raw.sentences ORDER BY sentence_id"
    )
    save_table(database, "raw.obligations", find_obligations(sentences))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings())
