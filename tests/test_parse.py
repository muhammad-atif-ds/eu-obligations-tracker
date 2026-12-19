"""Check the parser on small examples that copy the layouts of real directives."""

import pytest

from src.parse.articles import parse_articles
from src.parse.run import sentences_of_act
from src.parse.sentences import split_sentences


def page(*blocks: str) -> bytes:
    """Build a small law. Each block becomes one <p>, as in the real files."""
    articles = "".join(f"<p>{block}</p>" for block in blocks)
    return (
        "<html><body><p>Whereas this introduction shall be skipped,</p>"
        f"<p>HAS ADOPTED THIS DIRECTIVE:</p>{articles}"
        "<p>Done at Brussels, 1 May 2000.</p><p>ANNEX text that shall be skipped.</p></body></html>"
    ).encode()


def test_keeps_only_the_articles_and_drops_titles() -> None:
    paragraphs = parse_articles(
        page("Article 1", "Scope", "1.   First rule.", "2.   Second rule.", "Article 2", "Third.")
    )
    assert [(p.article_no, p.paragraph_no, p.text) for p in paragraphs] == [
        ("1", "1", "First rule."),
        ("1", "2", "Second rule."),
        ("2", None, "Third."),
    ]


def test_signature_in_the_same_paragraph_as_the_last_article() -> None:
    """In some older texts (such as 31992L0002), "Done at" follows the last sentence."""
    raw = (
        "<html><body><p>HAS ADOPTED THIS DIRECTIVE:</p><p>Article 1</p>"
        "<p>This Directive is addressed to the Member States. Done at Brussels, 13 May 1992.</p>"
        "<p>ANNEX text that shall be skipped.</p></body></html>"
    ).encode()
    assert [p.text for p in parse_articles(raw)] == [
        "This Directive is addressed to the Member States."
    ]


def test_list_items_stay_with_their_first_line() -> None:
    paragraphs = parse_articles(
        page("Article 1", "Member States shall:", "(a)", "monitor water;", "(b) report.", "Next.")
    )
    assert [p.text for p in paragraphs] == [
        "Member States shall: (a) monitor water; (b) report.",
        "Next.",
    ]


def test_quoted_articles_are_marked_as_amendments() -> None:
    paragraphs = parse_articles(
        page(
            "Article 1",
            "Article 2 is replaced by the following:",
            "‘Article 2",
            "Member States shall report.’;",
            "Article 2",
            "This Directive shall enter into force.",
        )
    )
    assert [(p.article_no, p.is_amendment) for p in paragraphs] == [
        ("1", False),
        ("1", True),
        ("2", False),
    ]


def test_heading_after_a_skipped_table_is_found() -> None:
    """Happened in 32016L2284: "(g)" was joined with "Article 20", so the article was missed."""
    table = '(g)</p><p class="oj-tbl-txt">data'
    paragraphs = parse_articles(page("Article 1", "Rule one.", table, "Article 2", "Rule two."))
    assert [p.article_no for p in paragraphs] == ["1", "2"]


def test_page_without_articles_is_an_error() -> None:
    with pytest.raises(ValueError, match="Start of the articles"):
        parse_articles(b"<html><body><p>Page not found</p></body></html>")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("One. Two.", ["One.", "Two."]),
        ("See Regulation (EC) No. 5. Next one.", ["See Regulation (EC) No. 5.", "Next one."]),
        ("Use 2.5 mg, e.g. Lead. Stop.", ["Use 2.5 mg, e.g. Lead.", "Stop."]),
    ],
)
def test_split_sentences(text: str, expected: list[str]) -> None:
    assert split_sentences(text) == expected


def test_sentence_ids_are_unique_and_stable() -> None:
    raw = page("Article 1", "One. Two.", "Three.")
    rows = sentences_of_act("32008L0098", raw)
    assert [row["sentence_id"] for row in rows] == [
        "32008L0098-0001",
        "32008L0098-0002",
        "32008L0098-0003",
    ]
    assert rows == sentences_of_act("32008L0098", raw)
