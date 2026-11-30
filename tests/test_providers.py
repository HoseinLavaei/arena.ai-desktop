"""Your own AI providers (v1.7.0): arena/providers.py with the network faked."""
import json

import pytest

from arena import providers


@pytest.fixture(autouse=True)
def _fresh_store(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "PROVIDERS_FILE", tmp_path / "providers.json")


class FakeResp:
    """Just enough of requests.Response for providers.py: JSON bodies and event streams."""

    def __init__(self, status=200, body=None, chunks=(), headers=None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self._chunks = [c.encode() if isinstance(c, str) else c for c in chunks]
        self.raw = type("Raw", (), {"chunked": True})()
        self.text = json.dumps(body) if body is not None else ""
        self.closed = False

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body

    def iter_content(self, chunk_size=None):
        yield from self._chunks

    def close(self):
        self.closed = True


def sse(*objs):
    return "".join(f"data: {o if isinstance(o, str) else json.dumps(o)}\n\n" for o in objs)


def provider(**kw):
    p = {"id": "t", "preset": "openai", "kind": "openai", "base_url": "https://api.example/v1", "api_key": "sk-test-1234"}
    p.update(kw)
    return p


# ------------------------------------------------------------- validation & storage


def test_normalize_rejects_unknown_preset_and_bad_url():
    with pytest.raises(ValueError, match="Unknown provider"):
        providers.normalize({"preset": "nope", "api_key": "k"})
    with pytest.raises(ValueError, match="http"):
        providers.normalize({"preset": "custom", "base_url": "ftp://x"})
    with pytest.raises(ValueError, match="needs an API key"):
        providers.normalize({"preset": "openai"})


def test_normalize_strips_pasted_paths_and_allows_keyless_local_servers():
    rec = providers.normalize({"preset": "custom", "base_url": "http://127.0.0.1:8000/v1/chat/completions/"})
    assert rec["base_url"] == "http://127.0.0.1:8000/v1"
    assert providers.normalize({"preset": "ollama"})["base_url"] == "http://127.0.0.1:11434/v1"
    assert providers.normalize({"preset": "perplexity", "api_key": "k"})["manual_models"][0] == "sonar"


def test_upsert_keeps_key_secret_and_unique_ids():
    a = providers.upsert({"preset": "gemini", "api_key": "AQ.secret-value-9876"})
    b = providers.upsert({"preset": "gemini", "api_key": "other-key-5555"})
    assert (a["id"], b["id"]) == ("gemini", "gemini-2")
    pub = providers.public(providers.all_providers()[0])
    assert "key" not in pub and pub["key_hint"] == "…9876" and pub["has_key"] is True
    assert providers.get("gemini")["api_key"] == "AQ.secret-value-9876"
    # Saving again without a key keeps the stored one.
    providers.upsert({"id": "gemini", "name": "Renamed"})
    assert providers.get("gemini")["api_key"] == "AQ.secret-value-9876"
    assert providers.get("gemini")["name"] == "Renamed"
    with pytest.raises(KeyError):
        providers.upsert({"id": "missing", "api_key": "x"})


def test_changing_endpoint_or_key_drops_the_stale_model_list():
    providers.upsert({"preset": "openai", "api_key": "k1"})
    providers._update("openai", models=[{"id": "m", "kind": "chat"}], probes={"m": "verified"})
    providers.upsert({"id": "openai", "name": "Same endpoint"})
    assert providers.get("openai")["models"]  # name change only: list kept
    providers.upsert({"id": "openai", "api_key": "k2"})
    assert providers.get("openai")["models"] == [] and providers.get("openai")["probes"] == {}


def test_remove_and_onboarding():
    providers.upsert({"preset": "xai", "api_key": "k"})
    assert providers.remove("xai") is True and providers.remove("xai") is False
    assert providers.onboarding() is None
    providers.set_onboarding("own")
    assert providers.onboarding() == "own"
    with pytest.raises(ValueError):
        providers.set_onboarding("maybe")


def test_parse_uid_keeps_colons_in_model_ids():
    assert providers.parse_uid("byok:ollama:llama3.1:8b") == ("ollama", "llama3.1:8b")
    for bad in ("", "byok:", "byok:p:", "arena:p:m", "byok::m"):
        with pytest.raises(ValueError):
            providers.parse_uid(bad)


def test_server_settings_key_is_created_once_and_rotates():
    first = providers.server_settings()
    assert first["key"].startswith("sk-arena-") and first["port"] == 20141 and not first["enabled"]
    assert providers.server_settings()["key"] == first["key"]
    rotated = providers.save_server_settings(enabled=True, port=21000, rotate_key=True)
    assert rotated["key"] != first["key"] and rotated["enabled"] and rotated["port"] == 21000
    with pytest.raises(ValueError):
        providers.save_server_settings(port=80)


# ------------------------------------------------------------- model capabilities


def test_model_info_reads_openrouter_metadata_and_gemini_ids():
    p = provider(preset="openrouter")
    tools = providers.model_info({"id": "x/y", "name": "Y", "supported_parameters": ["tools", "temperature"],
                                  "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                                  "context_length": 128000}, p)
    assert (tools["tools"], tools["vision"], tools["kind"], tools["context"]) == ("yes", True, "chat", 128000)
    no_tools = providers.model_info({"id": "x/z", "supported_parameters": ["temperature"]}, p)
    assert no_tools["tools"] == "no"
    image_only = providers.model_info({"id": "x/img", "architecture": {"output_modalities": ["image"]}}, p)
    assert image_only["kind"] == "other"
    g = providers.model_info({"id": "models/gemini-3-flash-preview", "display_name": "Gemini 3 Flash"}, provider(preset="gemini"))
    assert (g["id"], g["name"], g["tools"], g["kind"]) == ("gemini-3-flash-preview", "Gemini 3 Flash", "likely", "chat")


@pytest.mark.parametrize("mid", ["text-embedding-3-small", "gemini-2.5-flash-preview-tts", "whisper-1",
                                 "gpt-image-1", "gemini-2.5-flash-image", "omni-moderation-latest", "veo-3"])
def test_non_chat_models_stay_out_of_the_picker(mid):
    assert providers.model_info({"id": mid}, provider())["kind"] == "other"


def test_probe_result_overrides_the_guess_and_anthropic_always_has_tools():
    p = provider(probes={"llama-local": "failed"})
    assert providers.model_info({"id": "llama-local"}, p)["tools"] == "failed"
    assert providers.model_info({"id": "claude-x"}, provider(kind="anthropic"))["tools"] == "yes"
    assert providers.model_info({"id": "gemma-4-31b-it"}, provider())["tools"] == "unknown"


def test_fetch_models_sorts_tool_models_first_and_adds_manual_ids(monkeypatch):
    body = {"data": [{"id": "zz-unknown-model"}, {"id": "gpt-5-mini"}, {"id": "text-embedding-3-large"}]}
    monkeypatch.setattr(providers.requests, "get", lambda *a, **k: FakeResp(body=body))
    models = providers.fetch_models(provider(manual_models=["my-finetune"]))
    assert [m["id"] for m in models] == ["gpt-5-mini", "my-finetune", "zz-unknown-model", "text-embedding-3-large"]


def test_fetch_models_falls_back_to_manual_ids_when_the_list_404s(monkeypatch):
    monkeypatch.setattr(providers.requests, "get", lambda *a, **k: FakeResp(404, {"error": {"message": "no"}}))
    assert [m["id"] for m in providers.fetch_models(provider(manual_models=["sonar"]))] == ["sonar"]
    with pytest.raises(providers.ProviderError) as e:
        providers.fetch_models(provider())
    assert e.value.status == 404


def test_errors_are_explained(monkeypatch):
    monkeypatch.setattr(providers.requests, "get", lambda *a, **k: FakeResp(401, [{"error": {"message": "API key not valid"}}]))
    with pytest.raises(providers.ProviderError, match="rejected the API key.*API key not valid"):
        providers.fetch_models(provider())
    monkeypatch.setattr(providers.requests, "get",
                        lambda *a, **k: FakeResp(429, {"error": {"message": "quota"}}, headers={"Retry-After": "17"}))
    with pytest.raises(providers.ProviderError, match="retry in 17s"):
        providers.fetch_models(provider())

    def offline(*a, **k):
        raise providers.requests.ConnectionError("refused")
    monkeypatch.setattr(providers.requests, "get", offline)
    with pytest.raises(providers.ProviderError, match="Could not reach"):
        providers.fetch_models(provider())


def test_headers_per_provider():
    assert providers._headers(provider())["Authorization"] == "Bearer sk-test-1234"
    assert "Authorization" not in providers._headers(provider(api_key=""))
    ant = providers._headers(provider(kind="anthropic"))
    assert ant["x-api-key"] == "sk-test-1234" and "anthropic-version" in ant
    assert providers._headers(provider(preset="openrouter"))["X-Title"] == "Arena Desktop"


def test_catalog_lists_enabled_chat_models_only():
    providers.upsert({"preset": "openai", "api_key": "k"})
    providers.upsert({"preset": "groq", "api_key": "k"})
    providers._update("openai", models=[{"id": "gpt-5", "name": "GPT-5", "kind": "chat", "tools": "likely"},
                                        {"id": "emb", "name": "emb", "kind": "other", "tools": "unknown"}])
    providers._update("groq", models=[{"id": "llama", "name": "Llama", "kind": "chat", "tools": "likely"}], enabled=False)
    assert [m["uid"] for m in providers.catalog()] == ["byok:openai:gpt-5"]
    assert providers.tools_state("openai", "gpt-5") == "likely"
    assert providers.tools_state("openai", "missing") == "unknown"


# ------------------------------------------------------------- streaming


def run_stream(monkeypatch, chunks, kind="openai", tools=None, status=200, body=None):
    sent = {}

    def fake_post(url, headers=None, json=None, stream=False, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return FakeResp(status, body, chunks=chunks)
    monkeypatch.setattr(providers.requests, "post", fake_post)
    events = list(providers.stream_chat(provider(kind=kind), "m", [{"role": "user", "content": "hi"}], tools))
    return events, sent


def test_openai_stream_text_reasoning_usage_and_split_tool_call(monkeypatch):
    stream = sse(
        {"choices": [{"delta": {"reasoning_content": "think"}}]},
        {"choices": [{"delta": {"content": "Hel"}}]},
        {"choices": [{"delta": {"content": "lo"}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "ls", "arguments": "{\"pa"}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "th\": \".\"}"}}]}}]},
        {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 2}},
        "[DONE]")
    # Cut the byte stream in awkward places: lines and UTF-8 must survive any chunking.
    raw = stream.encode()
    chunks = [raw[i:i + 7] for i in range(0, len(raw), 7)]
    events, sent = run_stream(monkeypatch, chunks, tools=[providers.PROBE_TOOL])
    assert sent["url"].endswith("/chat/completions") and sent["body"]["stream"] is True
    assert sent["body"]["tools"] == [providers.PROBE_TOOL]
    assert ("reasoning", "think") in events
    assert "".join(v for k, v in events if k == "text") == "Hello"
    assert ("usage", {"prompt_tokens": 3, "completion_tokens": 2}) in events
    calls = dict(events)["tool_calls"]
    assert calls == [{"id": "c1", "type": "function", "function": {"name": "ls", "arguments": "{\"path\": \".\"}"}}]


def test_gemini_style_tool_calls_without_index_keep_thought_signature(monkeypatch):
    sig = {"google": {"thought_signature": "abc"}}
    stream = sse(
        {"choices": [{"delta": {"role": "assistant", "tool_calls": [
            {"id": "g1", "type": "function", "function": {"name": "a", "arguments": "{}"}, "extra_content": sig},
            {"id": "g2", "type": "function", "function": {"name": "b", "arguments": "{\"x\":1}"}}]}, "index": 0}]},
        {"choices": [{"delta": {"role": "assistant"}, "finish_reason": "stop", "index": 0}]}, "[DONE]")
    events, _ = run_stream(monkeypatch, [stream])
    calls = dict(events)["tool_calls"]
    assert [c["id"] for c in calls] == ["g1", "g2"] and calls[0]["extra_content"] == sig
    assert calls[1]["function"]["arguments"] == "{\"x\":1}"


def test_non_ascii_text_is_utf8_even_when_split_mid_character(monkeypatch):
    raw = sse({"choices": [{"delta": {"content": "héllo – 😀"}}]}).encode("utf-8")
    events, _ = run_stream(monkeypatch, [raw[:22], raw[22:23], raw[23:]])
    assert "".join(v for k, v in events if k == "text") == "héllo – 😀"


def test_error_inside_the_stream_and_http_errors_raise(monkeypatch):
    with pytest.raises(providers.ProviderError, match="model overloaded"):
        run_stream(monkeypatch, [sse({"error": {"message": "model overloaded"}})])
    with pytest.raises(providers.ProviderError, match="HTTP 503"):
        run_stream(monkeypatch, [], status=503, body={"error": {"message": "high demand"}})


def test_should_stop_ends_the_stream_early(monkeypatch):
    monkeypatch.setattr(providers.requests, "post", lambda *a, **k: FakeResp(chunks=[sse(
        {"choices": [{"delta": {"content": "a"}}]}, {"choices": [{"delta": {"content": "b"}}]})]))
    seen = []
    for kind, value in providers.stream_chat(provider(), "m", [], should_stop=lambda: bool(seen)):
        seen.append(value)
    assert seen == ["a"]


def test_anthropic_messages_and_stream_conversion(monkeypatch):
    msgs = [{"role": "system", "content": "be brief"}, {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "t1", "function": {"name": "ls", "arguments": "{\"path\":\".\"}"}}]},
            {"role": "tool", "tool_call_id": "t1", "content": "a.txt"},
            {"role": "tool", "tool_call_id": "t2", "content": "b.txt"}]
    system, out = providers._to_anthropic(msgs)
    assert system == "be brief"
    assert out[1]["content"][0] == {"type": "tool_use", "id": "t1", "name": "ls", "input": {"path": "."}}
    assert [b["tool_use_id"] for b in out[2]["content"]] == ["t1", "t2"]  # consecutive results share one user turn

    stream = sse(
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text"}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Sure"}},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "tu1", "name": "ls"}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"path\":"}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "\".\"}"}},
        {"type": "message_delta", "usage": {"output_tokens": 9}})
    events, sent = run_stream(monkeypatch, [stream], kind="anthropic", tools=[providers.PROBE_TOOL])
    assert sent["url"].endswith("/messages") and sent["body"]["max_tokens"] > 0
    assert sent["body"]["tools"][0]["name"] == "get_current_time"
    assert ("text", "Sure") in events
    assert dict(events)["tool_calls"][0]["function"] == {"name": "ls", "arguments": "{\"path\":\".\"}"}


def test_probe_tools_records_verified_or_failed(monkeypatch):
    providers.upsert({"preset": "openai", "api_key": "k"})
    providers._update("openai", models=[{"id": "m1", "kind": "chat", "tools": "likely"}])
    calls = [[{"id": "x", "function": {"name": "get_current_time", "arguments": "{}"}}]]
    monkeypatch.setattr(providers, "stream_chat", lambda *a, **k: iter([("tool_calls", calls[0])]))
    assert providers.probe_tools("openai", "m1") is True
    assert providers.tools_state("openai", "m1") == "verified"
    monkeypatch.setattr(providers, "stream_chat", lambda *a, **k: iter([("text", "It is noon.")]))
    assert providers.probe_tools("openai", "m1") is False
    assert providers.tools_state("openai", "m1") == "failed"


def test_probe_does_not_blame_the_model_for_a_bad_key(monkeypatch):
    providers.upsert({"preset": "openai", "api_key": "k"})

    def boom(*a, **k):
        raise providers.ProviderError("rejected", 401)
    monkeypatch.setattr(providers, "stream_chat", boom)
    with pytest.raises(providers.ProviderError):
        providers.probe_tools("openai", "m1")
    assert "m1" not in providers.get("openai")["probes"]


def test_bare_host_is_retried_as_v1_and_the_failure_is_reported(monkeypatch):
    from arena import providers

    class _Reply:
        def json(self):
            return {"data": [{"id": "deepseek-v4.1-flash"}]}

    def fake_get(p, path):
        if not p["base_url"].endswith("/v1"):
            raise providers.ProviderError("Endpoint or model not found (HTTP 404).")
        return _Reply()

    monkeypatch.setattr(providers, "_get", fake_get)
    record = {"preset": "custom", "kind": "openai", "base_url": "http://host.test", "manual_models": []}
    assert [m["id"] for m in providers.fetch_models(record)] == ["deepseek-v4.1-flash"]
    assert record["base_url"] == "http://host.test/v1" and record["list_error"] == ""

    # A path the user typed is never rewritten, and typed ids no longer hide the failure.
    record = {"preset": "custom", "kind": "openai", "base_url": "http://host.test/api", "manual_models": ["m1"]}
    assert [m["id"] for m in providers.fetch_models(record)] == ["m1"]
    assert record["base_url"] == "http://host.test/api" and "404" in record["list_error"]
