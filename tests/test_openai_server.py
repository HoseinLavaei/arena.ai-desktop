"""Local OpenAI-compatible endpoint (issue #17): arena/openai_server.py over real HTTP."""
import json

import pytest
import requests

from arena.openai_server import OpenAIServer


class Upstream(Exception):
    def __init__(self, msg, status):
        super().__init__(msg)
        self.status = status


def chat_fn(body, session):
    model = body["model"]
    if model == "bad":
        raise Upstream("no such model", 404)
    if model == "tools":
        yield "tool_calls", [{"id": "c1", "type": "function", "function": {"name": "ls", "arguments": "{}"}}]
        return
    yield "reasoning", "hmm"
    yield "text", f"hello {session or 'anon'}"
    if model == "midfail":
        raise Upstream("stream broke", 502)
    yield "usage", {"prompt_tokens": 3, "completion_tokens": 2}


@pytest.fixture
def srv():
    s = OpenAIServer(models_fn=lambda: [{"id": "p/m", "owned_by": "p"}], chat_fn=chat_fn)
    assert s.start(0, "sk-arena-test")
    yield s, f"http://127.0.0.1:{s.port}/v1", {"Authorization": "Bearer sk-arena-test"}
    s.stop()
    assert not s.running


def test_auth_host_and_paths(srv):
    s, base, auth = srv
    assert requests.get(base + "/models", timeout=5).status_code == 401
    assert requests.get(base + "/models", headers={"Authorization": "Bearer wrong"}, timeout=5).status_code == 401
    assert requests.get(base + "/models", headers={**auth, "Host": "evil.example"}, timeout=5).status_code == 403
    assert requests.get(base.replace("/v1", "/health"), timeout=5).json()["status"] == "ok"
    assert requests.get(base + "/nope", headers=auth, timeout=5).status_code == 404
    assert requests.get(base + "/models", headers={"x-api-key": "sk-arena-test"}, timeout=5).status_code == 200
    data = requests.get(base + "/models", headers=auth, timeout=5).json()
    assert data["object"] == "list" and data["data"][0]["id"] == "p/m"


def test_bad_bodies(srv):
    _, base, auth = srv
    url = base + "/chat/completions"
    assert requests.post(url, headers=auth, data=b"not json", timeout=5).status_code == 400
    assert requests.post(url, headers=auth, data=b"[1]", timeout=5).status_code == 400
    r = requests.post(url, headers=auth, json={"model": "bad", "messages": []}, timeout=5)
    assert r.status_code == 404 and r.json()["error"]["message"] == "no such model"


def test_completion_with_session_reasoning_usage_and_tools(srv):
    _, base, auth = srv
    r = requests.post(base + "/chat/completions", headers={**auth, "X-Session-Id": "s1"}, timeout=5,
                      json={"model": "p/m", "messages": [{"role": "user", "content": "hi"}]})
    msg = r.json()["choices"][0]
    assert msg["message"]["content"] == "hello s1" and msg["message"]["reasoning_content"] == "hmm"
    assert msg["finish_reason"] == "stop" and r.json()["usage"]["total_tokens"] == 5
    r = requests.post(base + "/chat/completions", headers=auth, timeout=5, json={"model": "tools", "messages": []})
    choice = r.json()["choices"][0]
    assert choice["finish_reason"] == "tool_calls" and choice["message"]["tool_calls"][0]["function"]["name"] == "ls"


def stream(base, auth, model):
    r = requests.post(base + "/chat/completions", headers=auth, timeout=5, stream=True,
                      json={"model": model, "stream": True, "messages": []})
    return r, [line[6:] for line in r.iter_lines(decode_unicode=True) if line.startswith("data: ")]


def test_streaming_ends_with_done_and_reports_late_errors_in_stream(srv):
    _, base, auth = srv
    r, lines = stream(base, auth, "p/m")
    assert r.headers["Content-Type"] == "text/event-stream" and lines[-1] == "[DONE]"
    chunks = [json.loads(x) for x in lines[:-1]]
    assert "".join(c["choices"][0]["delta"].get("content") or "" for c in chunks) == "hello anon"
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop" and chunks[-1]["usage"]["total_tokens"] == 5
    r, lines = stream(base, auth, "bad")
    assert r.status_code == 404  # failure before the first event: a normal HTTP error
    r, lines = stream(base, auth, "midfail")
    assert r.status_code == 200 and lines[-1] == "[DONE]"
    assert json.loads(lines[-2])["error"]["message"] == "stream broke"
    _, lines = stream(base, auth, "tools")
    deltas = [json.loads(x)["choices"][0] for x in lines[:-1]]
    assert deltas[-2]["delta"]["tool_calls"][0]["index"] == 0 and deltas[-1]["finish_reason"] == "tool_calls"


def test_busy_port_is_reported(srv):
    s, base, auth = srv
    other = OpenAIServer(models_fn=list, chat_fn=chat_fn)
    assert other.start(s.port, "k") is False and "not available" in other.error
