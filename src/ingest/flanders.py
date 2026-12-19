"""Link our directives to Flemish laws: python -m src.ingest.flanders

1. EUR-Lex: the Belgian measures for each directive -> data/bronze/measures
2. Codex Vlaanderen: find each Dutch measure, download the full law -> data/bronze/codex
3. Save raw.belgian_measures and raw.flemish_laws. dbt joins them to the directives.
"""

import json
import logging
from datetime import date
from pathlib import Path

import pandas as pd

from src.ingest.belgium import fetch_measures, save_measures
from src.ingest.codex import Codex, is_dutch, law_details
from src.load.database import save_table
from src.parse.run import latest_directive_list
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)

REFERENCES = ["reference_local", "reference_country", "reference_journal"]


def read_found(path: Path) -> dict:
    """The results of earlier runs: a match, or None when the measure is not in Codex."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def find_laws(
    measures: pd.DataFrame, codex: Codex, found_file: Path, force: bool = False
) -> pd.DataFrame:
    """Add codex_id, found_by and word_overlap to each measure (empty when not found).

    Each measure is looked up once. Most measures that are not found are federal or Brussels
    laws, which will never be in Codex, so they are not searched again unless `force` is used.
    """
    found = {} if force else read_found(found_file)
    dutch = measures.drop_duplicates("measure_id")
    dutch = dutch[dutch["title"].map(is_dutch)]
    to_look_up = dutch[~dutch["measure_id"].isin(found)]
    logger.info("%s Dutch measures, %s to look up in Codex", len(dutch), len(to_look_up))

    for measure in to_look_up.itertuples():
        references = [getattr(measure, field) for field in REFERENCES]
        found[measure.measure_id] = codex.find(measure.title, references)
    found_file.parent.mkdir(parents=True, exist_ok=True)
    found_file.write_text(json.dumps(found, indent=1), encoding="utf-8")

    matches = pd.DataFrame(
        [{"measure_id": measure_id, **match} for measure_id, match in found.items() if match],
        columns=["measure_id", "codex_id", "found_by", "word_overlap"],
    )
    logger.info("Found %s of %s Dutch measures in Codex", len(matches), len(dutch))
    return measures.merge(matches, on="measure_id", how="left")


def run(settings: dict, force: bool = False) -> None:
    """Fetch the measures, find them in Codex, download the laws and save the raw tables."""
    bronze = ROOT / settings["paths"]["bronze"]
    database = ROOT / settings["paths"]["database"]
    folder = bronze / "codex"

    directives = latest_directive_list(bronze)
    measures = fetch_measures(directives["celex_id"].tolist(), settings)
    save_measures(measures, bronze, date.today())

    codex = Codex(settings)
    measures = find_laws(measures, codex, folder / "found.json", force)
    measures["codex_id"] = measures["codex_id"].astype("Int64")  # empty when not found

    page = settings["codex"]["page"]
    laws = []
    for codex_id in sorted(measures["codex_id"].dropna().unique()):
        laws.append(law_details(codex.download(int(codex_id), folder / "laws", force), page))

    save_table(database, "raw.belgian_measures", measures)
    save_table(database, "raw.flemish_laws", pd.DataFrame(laws))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Link the directives to Flemish laws")
    parser.add_argument(
        "--force", action="store_true", help="look up and download all Codex laws again"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings(), args.force)
