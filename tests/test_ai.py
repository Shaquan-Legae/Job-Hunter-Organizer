"""How the app handles each kind of reply from Gemini, without calling it."""
import httpx
import pytest

from app import ai

GOOD = {"status": "completed", "steps": [
    {"type": "thought", "summary": []},
    {"type": "model_output", "content": [{"type": "text", "text": '{"a"'}, {"type": "text", "text": ": 1}"}]},
]}


def reply(monkeypatch, status=200, body=None, error=None):
    sent = {}

    def post(url, **request):
        sent.update(request, url=url)
        if error:
            raise error
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(ai.time, "sleep", lambda seconds: None)
    return sent


def test_reads_only_the_final_answer(monkeypatch):
    sent = reply(monkeypatch, body=GOOD)
    assert ai.ask("hello", {"type": "object"}) == '{"a": 1}'
    assert sent["json"]["store"] is False
    assert "secret-key" not in sent["url"]


@pytest.mark.parametrize("status, body, error, words", [
    (429, {}, None, "limit"),
    (403, {}, None, "rejected the key"),
    (500, {}, None, "500"),
    (503, {}, None, "too busy"),
    (200, {"status": "incomplete", "steps": []}, None, "couldn't be read"),
    (200, {"unexpected": True}, None, "couldn't be read"),
    (200, None, httpx.ReadTimeout("slow"), "too long"),
    (200, None, httpx.ConnectError("offline"), "internet"),
])
def test_failures_become_clear_messages(monkeypatch, status, body, error, words):
    reply(monkeypatch, status, body, error)
    with pytest.raises(ai.AIError, match=words) as caught:
        ai.ask("hello", {})
    assert "secret-key" not in str(caught.value)


def test_tries_again_when_gemini_is_overloaded(monkeypatch):
    reply(monkeypatch)
    answers = iter([httpx.Response(code, json=GOOD, request=httpx.Request("POST", "http://x")) for code in (503, 200)])
    monkeypatch.setattr(httpx, "post", lambda *a, **k: next(answers))
    assert ai.ask("hello", {}) == '{"a": 1}'


def test_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ai.AIError, match="GEMINI_API_KEY"):
        ai.ask("hello", {})
