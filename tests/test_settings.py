"""Check that the settings file loads and contains sensible values."""

from src.utils.config import load_settings


def test_settings_have_all_sections() -> None:
    assert set(load_settings()) == {
        "sources",
        "domains",
        "codex",
        "fetching",
        "paths",
        "llm",
        "goldplating",
    }


def test_requests_are_rate_limited() -> None:
    """We promised to be polite: at least 1 second between requests."""
    assert load_settings()["fetching"]["delay_seconds"] >= 1


def test_text_url_accepts_a_celex_id() -> None:
    url = load_settings()["sources"]["text_url"].format(celex_id="32008L0098")
    assert url.endswith("/32008L0098")


def test_llm_address_avoids_the_localhost_delay() -> None:
    """On Windows, "localhost" made every LLM question wait 2 seconds (IPv6 tried first)."""
    assert "localhost" not in load_settings()["llm"]["url"]
