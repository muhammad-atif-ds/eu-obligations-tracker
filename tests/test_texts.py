"""Check that texts are downloaded once, saved unchanged, and that errors are never saved."""

import pytest
from fakes import FakeResponse

from src.ingest import texts
from src.utils.config import load_settings

XHTML = "application/xhtml+xml"
HTML = "text/html"


@pytest.fixture
def server(monkeypatch):
    """A fake server. Fill `answers` with {(celex_id, format): response}; the rest is a 404."""
    answers, requested = {}, []

    def fake_get(url, fetching, headers):
        key = (url.split("/")[-1], headers["Accept"])
        requested.append(key)
        return answers.get(key, FakeResponse(404))

    monkeypatch.setattr(texts.http, "get", fake_get)
    return answers, requested


def test_saves_the_text_exactly_as_received(server, tmp_path) -> None:
    answers, _ = server
    content = "<p>Décision\r\n</p>".encode("latin-1")
    answers["32008L0098", XHTML] = FakeResponse(200, content, f"{XHTML};charset=UTF-8")
    assert texts.download_missing_texts(["32008L0098"], tmp_path, load_settings()) == []
    assert (tmp_path / "texts" / "32008L0098.xhtml").read_bytes() == content


def test_uses_html_when_there_is_no_xhtml(server, tmp_path) -> None:
    answers, _ = server
    answers["31992L0043", HTML] = FakeResponse(200, b"old text", HTML)
    assert texts.download_missing_texts(["31992L0043"], tmp_path, load_settings()) == []
    assert (tmp_path / "texts" / "31992L0043.html").exists()


def test_second_run_downloads_nothing_unless_forced(server, tmp_path) -> None:
    answers, requested = server
    answers["32008L0098", XHTML] = FakeResponse(200, b"text", XHTML)
    texts.download_missing_texts(["32008L0098"], tmp_path, load_settings())
    texts.download_missing_texts(["32008L0098"], tmp_path, load_settings())
    assert len(requested) == 1
    texts.download_missing_texts(["32008L0098"], tmp_path, load_settings(), force=True)
    assert len(requested) == 2


@pytest.mark.parametrize(
    "bad_answer",
    [
        FakeResponse(202, b"please wait", XHTML),  # what the EUR-Lex website does
        FakeResponse(200, b"error page", HTML),  # not the format we asked for
        FakeResponse(200, b"", XHTML),  # empty
    ],
)
def test_bad_answer_is_not_saved_and_does_not_stop_the_rest(server, tmp_path, bad_answer) -> None:
    answers, _ = server
    answers["32008L0098", XHTML] = bad_answer
    answers["32010L0075", XHTML] = FakeResponse(200, b"text", XHTML)
    failed = texts.download_missing_texts(["32008L0098", "32010L0075"], tmp_path, load_settings())
    assert failed == ["32008L0098"]
    assert [path.name for path in (tmp_path / "texts").iterdir()] == ["32010L0075.xhtml"]
