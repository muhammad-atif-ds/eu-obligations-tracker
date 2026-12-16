"""Load the project settings."""

from pathlib import Path

import yaml

# The project folder, two levels above src/utils/
ROOT = Path(__file__).parents[2]


def load_settings() -> dict:
    """Read config/settings.yaml into a dictionary."""
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
