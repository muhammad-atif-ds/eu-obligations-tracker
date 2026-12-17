"""Run dbt, which builds and tests the silver and gold tables: python -m src.transform.run

Other dbt commands work too, for example: python -m src.transform.run docs generate
"""

import logging
import os
import sys

from src.utils.config import ROOT, load_settings

logger = logging.getLogger(__name__)

PROJECT = ROOT / "dbt"


def run(settings: dict, command: list[str] | None = None) -> None:
    """Run a dbt command, by default "build": create all tables and test them."""
    # Imported here and not at the top: loading dbt changes the logging settings, which would
    # hide the messages of the other steps
    from dbt.cli.main import dbtRunner

    command = command or ["build"]
    # dbt reads the path of the database from this variable, see dbt/profiles.yml
    os.environ["TRACKER_DATABASE"] = str(ROOT / settings["paths"]["database"])

    folders = ["--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT)]
    result = dbtRunner().invoke([*command, *folders])
    if not result.success:
        raise RuntimeError(f"dbt {' '.join(command)} failed, see the messages above")
    logger.info("dbt %s finished", " ".join(command))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(load_settings(), sys.argv[1:])
