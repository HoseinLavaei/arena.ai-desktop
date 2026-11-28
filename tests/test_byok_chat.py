"""Own-API-key chats through /api/chat (v1.7.0), with the provider faked.

Covers the rule that Arena mode and own-key mode never mix, the native
tool loop (files, MCP, skills), and what the chat stores."""
import json

import pytest

import arena.web.app as web
from arena import providers

UID = "byok:openai:gpt-test"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "PROVIDERS_FILE", tmp_path / "providers.json")
    providers.upsert({"preset": "openai", "api_key": "sk-test"})
    providers._update("openai", models=[{"id": "gpt-test", "name": "GPT Test", "kind": "chat", "tools": "likely",
                                         "context": 128000}])


class FakeProvider:
    """Replaces providers.stream_chat; each call plays the next scripted list of events."""

    def __init__(self, *rounds):
        self.rounds = list(rounds)
        self.calls = []

    def __call__(self, prov, model, messages, tools=None, should_stop=None):
        self.calls.append({"model": model, "messages": json.loads(json.dumps(messages)), "tools": tools})
        events = self.rounds.pop(0) if self.rounds else [("text", "")]
        for event in events:
            if isinstance(event, Exception):
                raise event
            yield event


def own_mode():
    providers.set_onboarding("own")


def events_of(resp):
    return [json.loads(b[5:]) for b in resp.get_data(as_text=True).split("\n\n") if b.startswith("data:")]


def send(client, message="hi", **extra):
    return client.post("/api/chat", json={"message": message, "model_id": UID, "mode": "direct",
                                          "modality": "text", **extra})


def no_arena(monkeypatch):
    def boom():
        raise AssertionError("an own-key chat must never touch the Arena client")
    monkeypatch.setattr(web, "get_client", boom)


# ------------------------------------------------------------- Arena and own keys never mix


def test_own_key_chat_works_signed_out_and_is_saved_apart(monkeypatch):
    own_mode()
    no_arena(monkeypatch)
    fake = FakeProvider([("text", "po"), ("text", "ng"), ("usage", {"prompt_tokens": 10, "completion_tokens": 2})])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    client = web.app.test_client()
    evs = events_of(send(client, "Say pong"))
    assert "".join(e["text"] for e in evs if e["type"] == "text") == "pong"
    meta = next(e for e in evs if e["type"] == "meta")
    assert meta["byok"] is True and meta["names"]["a"].startswith("gpt-test")
    note = next(e["text"] for e in evs if e["type"] == "notice")
    assert "10 in · 2 out" in note and "128,000" in note
    saved = web._load_chat(meta["chat_id"])
    assert saved["source"] == "byok" and saved["model_a"] == UID and saved["eval_id"] is None
    assert saved["messages"][-1]["usage"] == {"in": 10, "out": 2}
    assert fake.calls[0]["messages"] == [{"role": "user", "content": "Say pong"}]
    assert fake.calls[0]["tools"] is None  # Workspace Sync off: plain chat


def test_arena_mode_refuses_own_key_models(monkeypatch):
    providers.set_onboarding("arena")
    monkeypatch.setattr(web.providers, "stream_chat", FakeProvider())
    r = send(web.app.test_client())
    assert r.status_code == 400 and r.get_json()["code"] == "mode_arena"


def test_own_mode_refuses_arena_models():
    own_mode()
    r = web.app.test_client().post("/api/chat", json={"message": "hi", "model_id": "arena-model-1",
                                                       "mode": "direct", "modality": "text"})
    assert r.status_code == 400 and r.get_json()["code"] == "mode_own"


def test_chat_lists_show_only_the_current_modes_chats():
    web._save_chat("11111111-1111-4111-8111-111111111111", "mine", [{"role": "user", "text": "a"}],
                   mode="direct", modality="text", model_a=UID, source="byok")
    web._save_chat("22222222-2222-4222-8222-222222222222", "arena", [{"role": "user", "text": "b"}],
                   mode="battle", modality="text")
    own_mode()
    ids = {c["id"] for c in web._list_chats()}
    assert "11111111-1111-4111-8111-111111111111" in ids and "22222222-2222-4222-8222-222222222222" not in ids
    providers.set_onboarding("arena")
    ids = {c["id"] for c in web._list_chats()}
    assert "22222222-2222-4222-8222-222222222222" in ids and "11111111-1111-4111-8111-111111111111" not in ids
    assert web.app.test_client().get("/api/arena-chats").status_code in (200, 401)
    own_mode()
    assert web.app.test_client().get("/api/arena-chats").get_json()["entries"] == []


def test_a_chat_keeps_its_side(monkeypatch):
    own_mode()
    monkeypatch.setattr(web.providers, "stream_chat", FakeProvider([("text", "x")]))
    client = web.app.test_client()
    arena_chat = "33333333-3333-4333-8333-333333333333"
    web._save_chat(arena_chat, "arena", [{"role": "user", "text": "q"}, {"role": "assistant", "text": "a"}],
                   mode="direct", modality="text", model_a="arena-model")
    r = send(client, chat_id=arena_chat)
    assert r.status_code == 400 and "runs on Arena" in r.get_json()["error"]
    byok_chat = "44444444-4444-4444-8444-444444444444"
    web._save_chat(byok_chat, "mine", [{"role": "user", "text": "q"}], mode="direct", modality="text",
                   model_a=UID, source="byok")
    r = client.post("/api/chat", json={"message": "hi", "chat_id": byok_chat, "model_id": "arena-model",
                                       "mode": "direct", "modality": "text"})
    assert r.status_code == 400 and r.get_json()["code"] == "unsupported_selection"


def test_removed_or_disabled_provider_is_refused():
    own_mode()
    providers.upsert({"id": "openai", "enabled": False})
    r = send(web.app.test_client())
    assert r.status_code == 400 and "turned off" in r.get_json()["error"]


# ------------------------------------------------------------- tools


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "project"
    ws.mkdir()
    before = web.load_config().get("workspace_dir")
    client = web.app.test_client()
    assert client.post("/api/workspace/set", json={"path": str(ws)}).status_code == 200
    assert client.post("/api/permission-mode", json={"mode": "bypassPermissions"}).status_code == 200
    yield ws
    client.post("/api/permission-mode", json={"mode": "default"})
    cfg = web.load_config()  # later tests expect the folder they had before
    if before:
        cfg["workspace_dir"] = before
    else:
        cfg.pop("workspace_dir", None)
    web.save_config(cfg)


def tool_call(name, args, cid="c1", **extra):
    return dict({"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}, **extra)


def test_tool_loop_writes_files_and_echoes_gemini_signature(monkeypatch, workspace):
    own_mode()
    sig = {"google": {"thought_signature": "sig-1"}}
    fake = FakeProvider([("tool_calls", [tool_call("write_file", {"path": "out/hello.txt", "content": "hi there"},
                                                   extra_content=sig)])],
                        [("text", "Done.")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    evs = events_of(send(web.app.test_client(), "make a file", tools=True))
    assert (workspace / "out" / "hello.txt").read_text() == "hi there"
    assert [e["tool"] for e in evs if e["type"] == "tool_call"] == ["write_file"]
    result = next(e for e in evs if e["type"] == "tool_result")
    assert result["ok"] is True and result["status"] == "ok"
    assert fake.calls[0]["messages"][0]["role"] == "system"
    assert {t["function"]["name"] for t in fake.calls[0]["tools"]} >= {"read_file", "write_file", "edit_file", "run_cmd"}
    second = fake.calls[1]["messages"]
    assistant = next(m for m in second if m["role"] == "assistant")
    assert assistant["tool_calls"][0]["extra_content"] == sig  # Gemini rejects the turn without it
    tool_msg = next(m for m in second if m["role"] == "tool")
    assert tool_msg["tool_call_id"] == "c1" and "hello.txt" in tool_msg["content"]
    saved = web._load_chat(next(e for e in evs if e["type"] == "meta")["chat_id"])
    assert saved["messages"][-1]["tools"][0]["tool"] == "write_file"
    assert saved["messages"][-1]["text"] == "Done."


def test_unknown_tools_and_bad_arguments_go_back_to_the_model(monkeypatch, workspace):
    own_mode()
    fake = FakeProvider([("tool_calls", [tool_call("nope", {}, "c1"), tool_call("read_file", ["not", "a dict"], "c2")])],
                        [("text", "ok")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    events_of(send(web.app.test_client(), "go", tools=True))
    replies = {m["tool_call_id"]: m["content"] for m in fake.calls[1]["messages"] if m["role"] == "tool"}
    assert "unknown tool" in replies["c1"]
    assert "not a JSON object" in replies["c2"]


def test_model_without_tools_chats_plainly(monkeypatch, workspace):
    own_mode()
    providers._update("openai", models=[{"id": "gpt-test", "name": "GPT Test", "kind": "chat", "tools": "failed"}])
    fake = FakeProvider([("text", "plain")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    evs = events_of(send(web.app.test_client(), tools=True))
    assert fake.calls[0]["tools"] is None
    assert any("cannot use tools" in e.get("text", "") for e in evs if e["type"] == "notice")


def test_mcp_tools_are_offered_and_called(monkeypatch, workspace):
    own_mode()
    alias = "mcp__x64dbg__debug_get_state"
    entry = {"alias": alias, "server": "x64dbg", "tool": "debug_get_state", "description": "State",
             "input_schema": {"$schema": "http://json-schema.org/draft-07/schema#", "type": "object", "properties": {}},
             "annotations": {"readOnlyHint": True}, "client": None}
    calls = []
    monkeypatch.setattr(web.CONNECTORS, "ensure_started", lambda timeout=30: {alias: entry})
    monkeypatch.setattr(web.CONNECTORS, "call", lambda a, args: calls.append((a, args)) or '{"state": "stopped"}')
    fake = FakeProvider([("tool_calls", [tool_call(alias, {})])], [("text", "stopped")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    evs = events_of(send(web.app.test_client(), "state?", tools=True))
    spec = next(t for t in fake.calls[0]["tools"] if t["function"]["name"] == alias)
    assert "$schema" not in spec["function"]["parameters"]  # Gemini refuses $-keywords
    assert calls == [(alias, {})]
    assert next(e for e in evs if e["type"] == "tool_result")["output"] == '{"state": "stopped"}'
    assert "MCP" in fake.calls[0]["messages"][0]["content"]


def test_installed_skills_are_listed_and_loadable(monkeypatch, workspace):
    own_mode()
    skill = workspace / ".arena" / "skills" / "release-notes"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: release-notes\ndescription: Write release notes\n---\nUse short bullets.\n")
    fake = FakeProvider([("tool_calls", [tool_call("use_skill", {"name": "release-notes"})])], [("text", "ok")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    events_of(send(web.app.test_client(), "notes", tools=True))
    assert "release-notes: Write release notes" in fake.calls[0]["messages"][0]["content"]
    tool_msg = next(m for m in fake.calls[1]["messages"] if m["role"] == "tool")
    assert "Use short bullets." in tool_msg["content"]


def test_project_memory_reaches_the_model(monkeypatch, workspace):
    own_mode()
    (workspace / "AGENTS.md").write_text("Always answer in French.")
    fake = FakeProvider([("text", "oui")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    events_of(send(web.app.test_client(), "hi", tools=True))
    assert "Always answer in French." in fake.calls[0]["messages"][0]["content"]


def test_provider_errors_become_retryable_error_events(monkeypatch):
    own_mode()
    fake = FakeProvider([providers.ProviderError("Rate limit or quota reached (HTTP 429).", 429)])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    evs = events_of(send(web.app.test_client()))
    err = next(e for e in evs if e["type"] == "error")
    assert err["retry"] is True and "429" in err["message"]
    assert evs[-1]["type"] == "done"


def test_history_is_sent_back_as_plain_turns(monkeypatch):
    own_mode()
    fake = FakeProvider([("text", "first")], [("text", "second")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    client = web.app.test_client()
    chat_id = next(e["chat_id"] for e in events_of(send(client, "one")) if e["type"] == "meta")
    events_of(send(client, "two", chat_id=chat_id))
    assert fake.calls[1]["messages"] == [{"role": "user", "content": "one"}, {"role": "assistant", "content": "first"},
                                         {"role": "user", "content": "two"}]


# ------------------------------------------------------------- helpers and API


def test_mcp_specs_fit_provider_limits():
    long = "mcp__" + "s" * 48 + "__" + "t" * 48
    specs, names = web._byok_mcp_tool_specs({long: {"server": "s", "tool": "t", "description": "d" * 3000,
                                                    "input_schema": {"type": "string"}}}, 5)
    name = specs[0]["function"]["name"]
    assert len(name) <= 64 and names[name] == long
    assert specs[0]["function"]["parameters"] == {"type": "object", "properties": {}}
    assert len(specs[0]["function"]["description"]) <= 1024
    assert web._byok_mcp_tool_specs({long: {}}, 0) == ([], {})


def test_providers_api_hides_keys_and_first_key_turns_on_own_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "PROVIDERS_FILE", tmp_path / "fresh.json")
    client = web.app.test_client()
    r = client.post("/api/providers", json={"preset": "deepseek", "api_key": "sk-secret-7777", "refresh": False})
    assert r.status_code == 200 and providers.onboarding() == "own"
    body = client.get("/api/providers").get_data(as_text=True)
    assert "sk-secret-7777" not in body
    assert client.get("/api/providers").get_json()["providers"][0]["key_hint"].endswith("7777")
    assert client.post("/api/providers", json={"preset": "nope", "api_key": "x"}).status_code == 400
    assert client.post("/api/providers/missing/delete").status_code == 404
    assert client.post("/api/onboarding", json={"choice": "maybe"}).status_code == 400


def test_local_api_lists_only_own_models_in_own_mode():
    own_mode()
    ids = [m["id"] for m in web._api_models_list()]
    assert ids == ["openai/gpt-test"]
    with pytest.raises(providers.ProviderError):
        list(web._api_chat({"model": "arena/anything", "messages": [{"role": "user", "content": "x"}]}, ""))
    with pytest.raises(providers.ProviderError) as e:
        list(web._api_chat({"model": "ghost/m", "messages": [{"role": "user", "content": "x"}]}, ""))
    assert e.value.status == 404


def test_every_permission_mode_has_a_note():
    # Bypass mode used to crash the Local Agent with KeyError: 'bypassPermissions'.
    assert set(web.permissions.MODES) <= set(web.agent.MODE_NOTES)


# ------------------------------------------------------------- skills, context, limits


def test_slash_command_loads_a_saved_skill_for_that_message(monkeypatch):
    own_mode()
    client = web.app.test_client()
    md = "---\nname: Haiku Mode\ndescription: Answer as a haiku\n---\nWrite every answer as a haiku.\n"
    listed = client.post("/api/skills", json={"content": md}).get_json()["skills"]
    assert [s["name"] for s in listed] == ["haiku-mode"] and listed[0]["global"] is True
    fake = FakeProvider([("text", "ok")], [("text", "ok")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    evs = events_of(send(client, "/haiku-mode describe rain"))
    first = fake.calls[0]["messages"]
    assert first[0]["role"] == "system" and "Write every answer as a haiku." in first[0]["content"]
    assert first[-1] == {"role": "user", "content": "describe rain"}
    assert any(e.get("text") == "Using skill: haiku-mode" for e in evs if e["type"] == "notice")
    events_of(send(client, "/unknown-skill hi"))  # not a skill: sent as typed
    assert fake.calls[1]["messages"][-1]["content"] == "/unknown-skill hi"
    assert client.post("/api/skills", json={"content": "no front matter"}).status_code == 400
    assert client.post("/api/skills/haiku-mode/delete").get_json()["skills"] == []
    assert client.post("/api/skills/haiku-mode/delete").status_code == 404


def test_tool_prompt_forbids_acting_on_chit_chat(monkeypatch, workspace):
    own_mode()
    fake = FakeProvider([("text", "Hello!")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    events_of(send(web.app.test_client(), "hi", tools=True))
    system = fake.calls[0]["messages"][0]["content"]
    assert "Never create files, install packages" in system and "just answer" in system


def test_auto_compact_keeps_the_newest_turns_that_fit(monkeypatch):
    own_mode()
    providers._update("openai", models=[{"id": "gpt-test", "name": "GPT Test", "kind": "chat", "tools": "likely",
                                         "context": 60}])  # 60 tokens -> 144 characters of history
    chat_id = "55555555-5555-4555-8555-555555555555"
    old = [{"role": "user", "text": "u" * 100}, {"role": "assistant", "text": "a" * 100},
           {"role": "user", "text": "recent question"}, {"role": "assistant", "text": "recent answer"}]
    web._save_chat(chat_id, "long", old, mode="direct", modality="text", model_a=UID, source="byok")
    fake = FakeProvider([("text", "ok")])
    monkeypatch.setattr(web.providers, "stream_chat", fake)
    evs = events_of(send(web.app.test_client(), "next", chat_id=chat_id))
    assert [m["content"] for m in fake.calls[0]["messages"]] == ["recent question", "recent answer", "next"]
    assert any("Auto-compact" in e.get("text", "") for e in evs if e["type"] == "notice")
    assert len(web._load_chat(chat_id)["messages"]) == 6  # the saved chat keeps everything


def test_rate_limit_headers_are_reported():
    left = providers.rate_limits({"x-ratelimit-remaining-requests": "99", "x-ratelimit-remaining-tokens": "40000",
                                  "x-ratelimit-reset-requests": "1m2s"})
    assert left == {"requests": "99", "tokens": "40000", "requests reset in": "1m2s"}
    assert providers.rate_limits({}) == {}
    note = web._byok_usage_note("openai", "gpt-test", {"in": 1200, "out": 30}, left)
    assert "1,200 in · 30 out" in note and "99 requests left" in note and "requests reset in 1m2s" in note
