"""Tests for the LLM step, with a fake Ollama: no model or GPU needed."""

import json

import pytest
import requests

from src.extract import llm

SETTINGS = {
    "llm": {
        "url": "http://ollama",
        "model": "test-model",
        "timeout_seconds": 5,
        "enabled": True,
        "context_tokens": 2048,
        "max_characters": 100,
    }
}

GOOD_ANSWER = {
    "reason": "Member States must send a report.",
    "is_obligation": True,
    "addressee": "member_state",
    "obligation_type": "reporting",
    "action": "report to the Commission",
    "deadline": "by 31 March 2027",
}


class FakeResponse:
    """Looks like the answer of Ollama's /api/chat."""

    def __init__(self, content: str) -> None:
        self.text = content

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return {"message": {"content": self.text}}


def fake_ollama(monkeypatch, content: str) -> list[dict]:
    """Make requests.post return this content. Returns the list of requests it received."""
    sent = []

    def post(url: str, json: dict, timeout: int) -> FakeResponse:
        sent.append(json)
        return FakeResponse(content)

    monkeypatch.setattr(llm.requests, "post", post)
    return sent


def test_answer_is_read_and_checked(monkeypatch) -> None:
    sent = fake_ollama(monkeypatch, json.dumps(GOOD_ANSWER))
    answer = llm.ask("Member States shall report to the Commission by 31 March 2027.", SETTINGS)

    assert answer["addressee"] == "member_state"
    assert answer["deadline"] == "by 31 March 2027"
    assert "seconds" in answer
    # Same answer every time, the answer must follow the schema, and no long "thinking"
    assert sent[0]["options"]["temperature"] == 0
    assert sent[0]["format"] == llm.SCHEMA
    assert sent[0]["think"] is False
    assert "Member States shall report" in sent[0]["messages"][0]["content"]


def test_unknown_category_is_refused(monkeypatch) -> None:
    fake_ollama(monkeypatch, json.dumps({**GOOD_ANSWER, "addressee": "farmers"}))
    with pytest.raises(llm.LlmError, match="Unknown addressee"):
        llm.ask("Farmers shall keep records.", SETTINGS)


def test_answer_that_is_not_json_is_refused(monkeypatch) -> None:
    fake_ollama(monkeypatch, "Sure! Here is my answer: yes")
    with pytest.raises(llm.LlmError, match="not valid JSON"):
        llm.ask("Member States shall report.", SETTINGS)


def test_one_failure_is_tried_again(monkeypatch) -> None:
    calls = []

    def post(url: str, **request) -> FakeResponse:
        calls.append(url)
        if len(calls) == 1:
            raise requests.HTTPError("500 Server Error")
        return FakeResponse(json.dumps(GOOD_ANSWER))

    monkeypatch.setattr(llm.requests, "post", post)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    assert llm.ask("Member States shall report.", SETTINGS)["addressee"] == "member_state"
    assert len(calls) == 2


def test_clear_message_when_ollama_is_not_running(monkeypatch) -> None:
    def post(url: str, json: dict, timeout: int) -> None:
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(llm.requests, "post", post)
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    with pytest.raises(llm.OllamaUnreachable, match="Is it running"):
        llm.ask("Member States shall report.", SETTINGS)


def test_docker_can_point_to_another_address(monkeypatch) -> None:
    """Inside Docker, Ollama is not on 127.0.0.1 but in the container called "ollama"."""
    assert llm.ollama_url(SETTINGS) == "http://ollama"
    monkeypatch.setenv("OLLAMA_URL", "http://ollama:11434")
    assert llm.ollama_url(SETTINGS) == "http://ollama:11434"


def test_a_sentence_too_long_for_the_model_is_not_sent(monkeypatch) -> None:
    sent = fake_ollama(monkeypatch, json.dumps(GOOD_ANSWER))
    with pytest.raises(llm.LlmError, match="too long"):
        llm.ask("Member States shall report. " * 10, SETTINGS)
    assert sent == []


def test_the_word_null_becomes_an_empty_field(monkeypatch) -> None:
    fake_ollama(monkeypatch, json.dumps(GOOD_ANSWER | {"deadline": "null", "action": " "}))
    answer = llm.ask("Member States shall report.", SETTINGS)
    assert answer["deadline"] is None
    assert answer["action"] is None
