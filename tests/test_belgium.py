"""Check that the Belgian measures are fetched and saved correctly, without internet."""

import json
from datetime import date

import pandas as pd
from fakes import FakeResponse

from src.ingest import belgium
from src.utils.config import load_settings


def test_the_query_asks_for_belgium_and_these_directives() -> None:
    query = belgium.build_query(["32008L0098", "32000L0060"])
    assert "country:BEL" in query
    assert '"32008L0098"^^xsd:string' in query and '"32000L0060"^^xsd:string' in query


def test_fetch_keeps_one_row_per_measure_and_directive(monkeypatch, tmp_path) -> None:
    row = {
        "celex_id": {"value": "32008L0098"},
        "measure_id": {"value": "72008L0098BEL_1"},
        "title": {"value": "VLAAMSE OVERHEID - Besluit"},
        "date_document": {"value": "2010-12-28"},
    }
    # The same measure twice, as when an optional field has two values
    content = json.dumps({"results": {"bindings": [row, row]}}).encode()
    monkeypatch.setattr(belgium.http, "get", lambda *args, **kwargs: FakeResponse(200, content))

    measures = belgium.fetch_measures(["32008L0098"], load_settings())
    path = belgium.save_measures(measures, tmp_path, date(2026, 12, 19))

    saved = pd.read_parquet(path)
    assert path.name == "belgian_measures_2026-12-19.parquet"
    assert len(saved) == 1
    assert saved["date_document"][0] == date(2010, 12, 28)
    assert saved["reference_local"].isna().all()  # missing optional fields become empty columns
