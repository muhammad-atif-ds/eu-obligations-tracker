"""Run the full pipeline: python main.py [--skip-download]

1. ingest    EUR-Lex -> data/bronze
2. parse     data/bronze -> raw tables in DuckDB
3. extract   raw sentences -> raw obligations (rules)
4. check     the local LLM checks each obligation -> raw.llm_answers (saved, so asked only once)
5. transform dbt builds and tests the silver and gold tables
"""

import argparse
import logging
import sys

from src.extract import llm_run as check
from src.extract import run as extract
from src.ingest import run as ingest
from src.parse import run as parse
from src.transform import run as transform
from src.utils.config import load_settings

logger = logging.getLogger(__name__)


def main() -> int:
    """Run all steps in order. Returns 0 if all went well, else 1."""
    parser = argparse.ArgumentParser(description="Run the full pipeline")
    parser.add_argument(
        "--skip-download", action="store_true", help="use the files already in data/bronze"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()

    if not args.skip_download:
        logger.info("Step 1 of 5: ingest")
        if ingest.run(settings):
            logger.error("Some texts are missing, so the pipeline stops here. Run it again.")
            return 1
    logger.info("Step 2 of 5: parse")
    parse.run(settings)
    logger.info("Step 3 of 5: extract")
    extract.run(settings)
    logger.info("Step 4 of 5: check with the LLM")
    check.run(settings)
    logger.info("Step 5 of 5: transform (dbt)")
    transform.run(settings)
    logger.info("Pipeline finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
