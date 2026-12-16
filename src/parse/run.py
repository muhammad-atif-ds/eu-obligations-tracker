"""Run the parsing step: python -m src.parse.run

Reads the raw files in data/bronze and fills silver.acts and silver.sentences.
"""

import logging
from pathlib import Path

import pandas as pd

from src.ingest.texts import find_saved_text
from src.load.database import run_checks, save_table
from src.parse.articles import parse_articles
from src.parse.sentences import split_sentences
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)

# Each query counts wrong rows, so every answer must be 0
CHECKS = {
    "duplicate acts": "SELECT count(*) - count(DISTINCT celex_id) FROM silver.acts",
    "duplicate sentences": "SELECT count(*) - count(DISTINCT sentence_id) FROM silver.sentences",
    "empty sentences": "SELECT count(*) FROM silver.sentences WHERE trim(text) = ''",
    "acts without sentences": """
        SELECT count(*) FROM silver.acts
        WHERE celex_id NOT IN (SELECT celex_id FROM silver.sentences)""",
    "sentences without act": """
        SELECT count(*) FROM silver.sentences
        WHERE celex_id NOT IN (SELECT celex_id FROM silver.acts)""",
}


def latest_directive_list(bronze: Path) -> pd.DataFrame:
    """Read the newest directive list. The date in the file name makes sorting work."""
    files = sorted((bronze / "metadata").glob("directives_*.parquet"))
    if not files:
        raise FileNotFoundError("No directive list found, run the ingestion step first")
    return pd.read_parquet(files[-1])


def sentences_of_act(celex_id: str, raw: bytes) -> list[dict]:
    """Split one act into sentences, ready for the silver.sentences table."""
    rows = []
    for paragraph in parse_articles(raw):
        for text in split_sentences(paragraph.text):
            rows.append(
                {
                    "sentence_id": f"{celex_id}-{len(rows) + 1:04d}",
                    "celex_id": celex_id,
                    "article_no": paragraph.article_no,
                    "paragraph_no": paragraph.paragraph_no,
                    "text": text,
                    "is_amendment": paragraph.is_amendment,
                }
            )
    return rows


def run(settings: dict) -> None:
    """Parse all acts and save them to DuckDB."""
    bronze = ROOT / settings["paths"]["bronze"]
    database = ROOT / settings["paths"]["database"]

    acts = latest_directive_list(bronze)
    sentences = []
    for celex_id in acts["celex_id"]:
        path = find_saved_text(celex_id, bronze / "texts")
        if path is None:
            raise FileNotFoundError(f"No text for {celex_id}, run the ingestion step again")
        sentences += sentences_of_act(celex_id, path.read_bytes())

    save_table(database, "silver.acts", acts)
    save_table(database, "silver.sentences", pd.DataFrame(sentences))
    run_checks(database, CHECKS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings())
