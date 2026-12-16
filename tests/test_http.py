"""Check the retries. Waiting is replaced by a list, so the tests run instantly."""

import pytest
import requests
from fakes import FakeResponse

from src.utils import http

FETCHING = {"delay_seconds": 1, "timeout_seconds": 5, "max_retries": 3, "backoff_seconds": 2}


@pytest.fixture
def server(monkeypatch):
    """Replace the internet by a list of answers. Returns (answers, waits)."""
    answers, waits = [], []

    def fake_get(*args, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(http.requests, "get", fake_get)
    monkeypatch.setattr(http.time, "sleep", waits.append)
    return answers, waits


def test_retries_after_temporary_problems(server) -> None:
    answers, waits = server
    answers += [FakeResponse(503), requests.Timeout(), FakeResponse(200)]
    assert http.get("http://test", FETCHING).status_code == 200
    # 1 s before every request, plus 2 s and 4 s after the failures
    assert waits == [1, 2, 1, 4, 1]


def test_gives_up_after_all_attempts(server) -> None:
    answers, _ = server
    answers += [FakeResponse(503)] * 4
    with pytest.raises(requests.RequestException, match="after 4 attempts"):
        http.get("http://test", FETCHING)
    assert answers == []


def test_404_is_returned_without_retrying(server) -> None:
    answers, waits = server
    answers += [FakeResponse(404)]
    assert http.get("http://test", FETCHING).status_code == 404
    assert waits == [1]
