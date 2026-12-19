"""Check how Flemish laws are split into sentences and how the Dutch rules find duties."""

import json

from src.extract.rules_nl import extract_obligation
from src.parse.flemish import clean_text, current_articles, sentences_of_law, split_sentences


def test_html_becomes_lines_of_text() -> None:
    raw = "De exploitant&nbsp;moet<br />een <b>register</b> bijhouden.<br/><br/>"
    assert clean_text(raw) == ["De exploitant moet", "een register bijhouden."]


def test_sentences_are_not_split_after_abbreviations() -> None:
    line = "Zoals vermeld in art. 5 moet de exploitant melden. Daarna beslist de minister."
    assert split_sentences(line) == [
        "Zoals vermeld in art. 5 moet de exploitant melden.",
        "Daarna beslist de minister.",
    ]


def write_law(tmp_path) -> object:
    """A law with a current article, a repealed version and an annex."""

    def version(number, text, end=None, kind="ART."):
        return {"ArtikelVersie": {"ArtikelNummer": number, "Tekst": text, "EindDatum": end,
                                  "ArtikelType": kind}}  # fmt: skip

    law = {"Inhoud": {"ArtikelVersies": [
        version("1", "De exploitant moet jaarlijks een verslag indienen bij de afdeling."),
        version("1", "Oude tekst die niet meer geldt voor iemand.", end="2020-01-01T00:00:00"),
        version("", "Tabel met grenswaarden voor de lozing.", kind="BIJLAGE"),
        version("2", "In artikel 3 wordt het woord jaar vervangen door het woord maand."),
    ]}}  # fmt: skip
    path = tmp_path / "7.json"
    path.write_text(json.dumps(law), encoding="utf-8")
    return path


def test_only_current_articles_are_kept(tmp_path) -> None:
    articles = current_articles(write_law(tmp_path))
    assert [article["article_no"] for article in articles] == ["1", "2"]


def test_sentences_know_their_law_and_amendments(tmp_path) -> None:
    rows = sentences_of_law(7, write_law(tmp_path))
    assert [row["flemish_sentence_id"] for row in rows] == ["7-00001", "7-00002"]
    assert [row["is_amendment"] for row in rows] == [False, True]


def test_rules_find_who_must_do_what() -> None:
    found = extract_obligation("De exploitant moet jaarlijks een verslag indienen bij de afdeling.")
    assert found == {"addressee": "business", "obligation_type": "reporting",
                     "deadline_text": "jaarlijks"}  # fmt: skip
    found = extract_obligation("Het is verboden afvalstoffen te verdunnen.")
    assert found["obligation_type"] == "prohibition"
    # Dutch glues words together: "distributienetbeheerder" is still a business
    found = extract_obligation(
        "De distributienetbeheerder moet de aanvraag binnen dertig dagen behandelen."
    )
    assert found["addressee"] == "business"
    assert found["deadline_text"] == "binnen dertig dagen"


def test_rules_skip_definitions_and_changes_to_other_laws() -> None:
    assert (
        extract_obligation(
            "Voor de toepassing van dit besluit wordt verstaan onder exploitant: wie moet melden."
        )
        is None
    )
    assert (
        extract_obligation(
            "In artikel 5 wordt de zin 'De exploitant moet melden' vervangen door wat volgt:"
        )
        is None
    )
    assert extract_obligation("De minister kan nadere regels vaststellen.") is None
