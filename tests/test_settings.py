"""Check that the settings file loads and contains sensible values."""

from pathlib import Path

import yaml

SETTINGS_FILE = Path(__file__).parents[1] / "config" / "settings.yaml"


def load_settings() -> dict:
    """Read settings.yaml into a dictionary."""
    return yaml.safe_load(SETTINGS_FILE.read_text(encoding="utf-8"))


def test_settings_have_all_sections() -> None:
    assert set(load_settings()) == {"sources", "domain", "fetching", "paths"}


def test_requests_are_rate_limited() -> None:
    """We promised to be polite: at least 1 second between requests."""
    assert load_settings()["fetching"]["delay_seconds"] >= 1


def test_text_url_accepts_a_celex_id() -> None:
    url = load_settings()["sources"]["text_url"].format(celex_id="32008L0098")
    assert url.endswith("/32008L0098")
