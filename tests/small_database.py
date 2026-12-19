"""A tiny database with one law and three sentences, two of which are obligations."""

from pathlib import Path

import pandas as pd

from src.extract.llm_run import create_answer_table
from src.extract.run import find_obligations
from src.load.database import save_table

ACT = {
    "celex_id": "A",
    "title": "Law A",
    "act_type": "DIR",
    "date_adopted": pd.Timestamp("2008-01-01"),
    "domain": "environment",
    "url": "http://test",
    "ingested_at": pd.Timestamp("2026-01-01"),
}


def fill_raw_tables(database: Path) -> None:
    """Write the raw tables, as the Python steps do. The LLM has not answered anything yet."""
    sentences = pd.DataFrame(
        {
            "sentence_id": ["A-0001", "A-0002", "A-0003"],
            "celex_id": "A",
            "article_no": "1",
            "paragraph_no": ["1", "2a", None],
            "text": [
                "Member States shall report on waste.",
                "The operator shall notify the authority.",
                "Member States may act.",
            ],
            "is_amendment": [False, True, False],
        }
    )
    save_table(database, "raw.acts", pd.DataFrame([ACT]))
    save_table(database, "raw.sentences", sentences)
    save_table(database, "raw.obligations", find_obligations(sentences))
    create_answer_table(database)
