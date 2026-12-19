"""A tiny database: one law with three sentences (two are obligations) and one Flemish law."""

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

# Law A is put into Flemish law by one Flemish decree, found in Codex by its date and title
MEASURE = {
    "celex_id": "A",
    "measure_id": "A-BEL-1",
    "title": "VLAAMSE OVERHEID - 1 JUNI 2010. - Decreet betreffende afval",
    "act_type": "Decreet",
    "date_document": pd.Timestamp("2010-07-01"),
    "codex_id": 7,
    "found_by": "date and title",
    "word_overlap": 1.0,
}
FLEMISH_LAW = {
    "codex_id": 7,
    "title": "betreffende afval",
    "law_type": "Decreet",
    "date_made": "2010-06-01",
    "date_published": "2010-07-01",
    "numac": 2010012345,
    "is_federal": False,
    "in_force": True,
    "url": "http://codex/7",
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
    save_table(database, "raw.belgian_measures", pd.DataFrame([MEASURE]))
    save_table(database, "raw.flemish_laws", pd.DataFrame([FLEMISH_LAW]))
