"""Run the full pipeline: python main.py [--skip-download]

1. ingest    EUR-Lex -> data/bronze
2. link      the Flemish laws for each directive (EUR-Lex + Codex Vlaanderen) -> raw tables
3. parse     data/bronze -> raw tables in DuckDB
4. extract   raw sentences -> raw obligations (rules)
5. check     the local LLM checks each obligation -> raw.llm_answers (saved, so asked only once)
6. flemish   the obligations in the Flemish laws (Dutch rules) -> raw.flemish_obligations
7. compare   each Flemish obligation against the EU (embeddings + LLM) -> raw.goldplating_answers
8. transform dbt builds and tests the silver and gold tables
"""

import argparse
import logging
import sys

from src.extract import flemish, goldplating
from src.extract import llm_run as check
from src.extract import run as extract
from src.ingest import flanders as link
from src.ingest import run as ingest
from src.parse import run as parse
from src.transform import run as transform
from src.utils.config import load_settings

logger = logging.getLogger(__name__)


def main() -> int:
    """Run all steps in order. Returns 0 if all went well, else 1."""
    parser = argparse.ArgumentParser(description="Run the full pipeline")
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="use the files in data/bronze and the Flemish laws linked before",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()

    if not args.skip_download:
        logger.info("Step 1 of 8: ingest")
        if ingest.run(settings):
            logger.error("Some texts are missing, so the pipeline stops here. Run it again.")
            return 1
        logger.info("Step 2 of 8: link to Flemish laws")
        link.run(settings)
    steps = [
        ("parse", parse.run),
        ("extract", extract.run),
        ("check with the LLM", check.run),
        ("find the Flemish obligations", flemish.run),
        ("compare with the EU", goldplating.run),
        ("transform (dbt)", transform.run),
    ]
    for number, (name, step) in enumerate(steps, start=3):
        logger.info("Step %s of 8: %s", number, name)
        step(settings)
    logger.info("Pipeline finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
