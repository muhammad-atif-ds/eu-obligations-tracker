"""Download the full text of each directive and save it exactly as received."""

import logging
from pathlib import Path

import requests

from src.utils import http

logger = logging.getLogger(__name__)

# File extension for each format we ask for in settings.yaml
EXTENSIONS = {"application/xhtml+xml": ".xhtml", "text/html": ".html"}


def find_saved_text(celex_id: str, folder: Path) -> Path | None:
    """Return the file we already have for this act, or None."""
    for extension in EXTENSIONS.values():
        path = folder / f"{celex_id}{extension}"
        if path.exists():
            return path
    return None


def download_text(celex_id: str, folder: Path, settings: dict) -> Path:
    """Download one act in the first format that exists, and save it."""
    sources = settings["sources"]
    url = sources["text_url"].format(celex_id=celex_id)

    for text_format in sources["text_formats"]:
        headers = {"Accept": text_format, "Accept-Language": sources["language"]}
        response = http.get(url, settings["fetching"], headers=headers)
        if response.status_code == 404:
            continue  # this act does not exist in this format, try the next one

        # Only save a real text: an error page must never end up in our data
        content_type = response.headers.get("Content-Type", "")
        if response.status_code != 200 or not content_type.startswith(text_format):
            raise ValueError(
                f"Unexpected answer: status {response.status_code}, type {content_type!r}"
            )
        if not response.content:
            raise ValueError("The text is empty")

        # Write to a temporary name first: a half-written file would be skipped on the next run
        path = folder / f"{celex_id}{EXTENSIONS[text_format]}"
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(response.content)
        temporary.replace(path)
        return path

    raise ValueError("No text found in any format")


def download_missing_texts(
    celex_ids: list[str], bronze: Path, settings: dict, force: bool = False
) -> list[str]:
    """Download the texts we don't have yet, or all of them with `force`.

    One failure does not stop the rest. Returns the CELEX IDs that failed.
    """
    folder = bronze / "texts"
    folder.mkdir(parents=True, exist_ok=True)

    todo = [c for c in celex_ids if force or find_saved_text(c, folder) is None]
    logger.info("%s texts to download, %s already saved", len(todo), len(celex_ids) - len(todo))

    failed = []
    for number, celex_id in enumerate(todo, start=1):
        try:
            path = download_text(celex_id, folder, settings)
            logger.info("[%s/%s] saved %s", number, len(todo), path.name)
        except (requests.RequestException, ValueError) as error:
            logger.error("[%s/%s] %s failed: %s", number, len(todo), celex_id, error)
            failed.append(celex_id)
    return failed
