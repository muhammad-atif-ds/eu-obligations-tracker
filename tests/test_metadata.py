"""Check that the directive list is fetched, checked and saved correctly."""

import json
from datetime import date

import pandas as pd
import pytest
from fakes import FakeResponse

from src.ingest import metadata
from src.utils.config import load_settings


def answer_with(monkeypatch, *celex_ids: str) -> None:
    """Let the fake endpoint return these directives."""
    rows = [
        {
            "celex_id": {"value": celex_id},
            "title": {"value": f"Title of {celex_id}"},
            "date_adopted": {"value": "2008-11-19"},
        }
        for celex_id in celex_ids
    ]
    content = json.dumps({"results": {"bindings": rows}}).encode()
    monkeypatch.setattr(metadata.http, "get", lambda *args, **kwargs: FakeResponse(200, content))


def test_fetch_then_save_keeps_the_data(monkeypatch, tmp_path) -> None:
    answer_with(monkeypatch, "32010L0075", "32008L0098")
    directives = metadata.fetch_directives(load_settings())
    path = metadata.save_directives(directives, tmp_path, date(2026, 12, 16))

    saved = pd.read_parquet(path)
    assert path.name == "directives_2026-12-16.parquet"
    assert saved["celex_id"].tolist() == ["32008L0098", "32010L0075"]
    assert saved["date_adopted"][0] == date(2008, 11, 19)
    assert set(saved.columns) == {
        "celex_id", "title", "act_type", "date_adopted", "domain", "url", "ingested_at",
    }  # fmt: skip


def test_saving_twice_on_one_day_gives_one_file(monkeypatch, tmp_path) -> None:
    answer_with(monkeypatch, "32008L0098")
    directives = metadata.fetch_directives(load_settings())
    for _ in range(2):
        metadata.save_directives(directives, tmp_path, date(2026, 12, 16))
    assert len(list((tmp_path / "metadata").iterdir())) == 1


def test_empty_answer_is_an_error(monkeypatch) -> None:
    answer_with(monkeypatch)
    with pytest.raises(ValueError, match="no directives"):
        metadata.fetch_directives(load_settings())


def test_duplicate_directive_is_an_error(monkeypatch) -> None:
    answer_with(monkeypatch, "32008L0098", "32008L0098")
    with pytest.raises(ValueError, match="more than once"):
        metadata.fetch_directives(load_settings())


def test_a_directive_in_two_areas_is_kept_once_for_the_first(monkeypatch) -> None:
    answer_with(monkeypatch, "32008L0098")  # the fake gives the same answer for every area
    directives = metadata.fetch_directives(load_settings())
    assert directives["celex_id"].tolist() == ["32008L0098"]
    assert directives["domain"].tolist() == ["environment"]


def test_in_force_filter_follows_the_settings() -> None:
    domains = load_settings()["domains"]
    assert "in-force" in metadata.build_query("ENV", domains | {"in_force_only": True})
    assert "in-force" not in metadata.build_query("ENV", domains | {"in_force_only": False})
