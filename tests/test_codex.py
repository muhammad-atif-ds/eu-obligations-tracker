"""Check how Belgian measures are found in Codex Vlaanderen, without internet."""

import json
from datetime import date

import pandas as pd
from fakes import FakeResponse

from src.ingest import codex, flanders
from src.utils.config import load_settings

TITLE = "VLAAMSE OVERHEID - 21 MEI 2010. - Besluit van de Vlaamse Regering betreffende de mestverwerking"  # noqa: E501


def test_numacs_come_from_year_and_number() -> None:
    references = ["2015/36022", None, float("nan"), "Ed. 2", "2004 / 35537"]
    assert codex.numac_candidates(references) == [2015036022, 2004035537]


def test_the_law_date_is_its_own_date() -> None:
    assert codex.law_date(TITLE) == date(2010, 5, 21)
    own_date = "Besluit van de Vlaamse Regering van 18 februari 2005 tot"
    assert codex.law_date(own_date) == date(2005, 2, 18)
    # This date belongs to the older law that is changed
    assert codex.law_date("Decreet tot wijziging van het decreet van 18 juli 2003") is None
    assert codex.law_date("Decreet betreffende de diepe ondergrond") is None


def test_word_overlap_ignores_text_in_brackets() -> None:
    codex_title = 'betreffende de mestverwerking (citeeropschrift: "het Mestbesluit")'
    assert codex.word_overlap(codex_title, TITLE) == 1.0
    added_later = "betreffende de [verwerking en] mestverwerking"
    assert codex.word_overlap(added_later, TITLE) == 1.0
    assert codex.word_overlap("tot wijziging van de wet op de havens", TITLE) < 0.8


def test_only_dutch_titles_are_looked_up() -> None:
    assert codex.is_dutch(TITLE)
    assert not codex.is_dutch("Arrêté du Gouvernement wallon instaurant une obligation")


def fake_codex(monkeypatch) -> list[str]:
    """Codex with two laws on 21 May 2010. Returns the list of paths that were asked."""
    asked = []
    day = {"ResultatenLijst": [
        {"Id": 1, "Opschrift": "tot wijziging van de wet op de havens"},
        {"Id": 2, "Opschrift": "betreffende de mestverwerking"},
    ]}  # fmt: skip

    def get(url, *args, **kwargs):
        asked.append(url)
        if url.endswith("Datum/2010/5/21"):
            return FakeResponse(200, json.dumps(day).encode())
        return FakeResponse(404, b"Not found")

    monkeypatch.setattr(codex.http, "get", get)
    return asked


def test_find_picks_the_law_with_the_same_title(monkeypatch) -> None:
    fake_codex(monkeypatch)
    found = codex.Codex(load_settings()).find(TITLE, ["2010/99999"])
    assert found == {"codex_id": 2, "found_by": "date and title", "word_overlap": 1.0}


def test_find_gives_up_when_no_title_is_close(monkeypatch) -> None:
    fake_codex(monkeypatch)
    title = "VLAAMSE OVERHEID - 21 MEI 2010. - Besluit van de Vlaamse Regering over iets anders"
    assert codex.Codex(load_settings()).find(title, []) is None


def test_measures_are_looked_up_only_once(monkeypatch, tmp_path) -> None:
    asked = fake_codex(monkeypatch)
    measures = pd.DataFrame({
        "measure_id": ["M1", "M2", "M3"], "celex_id": "A",
        "title": [TITLE, "Arrêté du Gouvernement wallon", TITLE.replace("21 MEI", "22 MEI")],
        "reference_local": None, "reference_country": None, "reference_journal": None,
    })  # fmt: skip
    found_file = tmp_path / "found.json"
    first = flanders.find_laws(measures, codex.Codex(load_settings()), found_file)
    assert first.set_index("measure_id")["codex_id"].to_dict()["M1"] == 2
    assert pd.isna(first.set_index("measure_id")["codex_id"]["M2"])  # French: not in Codex

    assert pd.isna(first.set_index("measure_id")["codex_id"]["M3"])  # no law on that day

    asked.clear()
    flanders.find_laws(measures, codex.Codex(load_settings()), found_file)
    assert asked == []  # M1 and M3 came from found.json, M2 is not Dutch

    flanders.find_laws(measures, codex.Codex(load_settings()), found_file, force=True)
    assert len(asked) == 2  # force: M1 and M3 are looked up again
