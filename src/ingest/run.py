"""Run the ingestion step: python -m src.ingest.run [--force]"""

import argparse
import logging
import sys
from datetime import date

from src.ingest.metadata import fetch_directives, save_directives
from src.ingest.texts import download_missing_texts
from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)


def run(settings: dict, force: bool = False) -> list[str]:
    """Fetch the directive list, then the missing texts. Returns the CELEX IDs that failed."""
    bronze = ROOT / settings["paths"]["bronze"]
    directives = fetch_directives(settings)
    save_directives(directives, bronze, date.today())
    failed = download_missing_texts(directives["celex_id"].tolist(), bronze, settings, force)

    if failed:
        logger.error("%s texts failed, run again to retry: %s", len(failed), ", ".join(failed))
    else:
        logger.info("Ingestion finished without errors")
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download EU directives to data/bronze")
    parser.add_argument("--force", action="store_true", help="download all texts again")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    sys.exit(1 if run(load_settings(), args.force) else 0)
