"""Find the obligations in the linked Flemish laws: python -m src.extract.flemish

Reads the laws saved in data/bronze/codex/laws and fills raw.flemish_sentences and
raw.flemish_obligations. Only Flemish laws that are still in force are used.
"""

import logging

import pandas as pd

from src.extract.rules_nl import extract_obligation
from src.load.database import read_table, save_table
from src.parse.flemish import sentences_of_law
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)


def find_obligations(sentences: pd.DataFrame) -> pd.DataFrame:
    """Apply the Dutch rules to every sentence. Returns one row per obligation."""
    rows = []
    for sentence in sentences.itertuples():
        obligation = extract_obligation(sentence.text)
        if obligation:
            rows.append(
                {
                    "flemish_obligation_id": f"FO-{sentence.flemish_sentence_id}",
                    "flemish_sentence_id": sentence.flemish_sentence_id,
                    "codex_id": sentence.codex_id,
                    **obligation,
                }
            )
    columns = ["flemish_obligation_id", "flemish_sentence_id", "codex_id", "addressee",
               "obligation_type", "deadline_text"]  # fmt: skip
    return pd.DataFrame(rows, columns=columns)


def run(settings: dict) -> None:
    """Split the Flemish laws into sentences, find the obligations and save both tables."""
    database = ROOT / settings["paths"]["database"]
    folder = ROOT / settings["paths"]["bronze"] / "codex" / "laws"
    laws = read_table(
        database,
        "SELECT codex_id FROM raw.flemish_laws WHERE NOT is_federal AND in_force ORDER BY codex_id",
    )
    rows = []
    for codex_id in laws["codex_id"]:
        rows += sentences_of_law(int(codex_id), folder / f"{codex_id}.json")
    columns = ["flemish_sentence_id", "codex_id", "article_no", "text", "is_amendment"]
    sentences = pd.DataFrame(rows, columns=columns)
    obligations = find_obligations(sentences)
    logger.info(
        "%s Flemish laws: %s sentences, %s obligations",
        len(laws), len(sentences), len(obligations),
    )  # fmt: skip
    save_table(database, "raw.flemish_sentences", sentences)
    save_table(database, "raw.flemish_obligations", obligations)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings())
