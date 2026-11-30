"""Own-key Battle, Side by Side and Merge: two lanes, hidden names, local vote, merged answer."""
import json

import pytest

import arena.web.app as web
from arena import providers

UID_A, UID_B = "byok:p1:model-one", "byok:p1:model-two"


@pytest.fixture
def client(monkeypatch):
    prov = {"id": "p1", "name": "Test", "enabled": True, "kind": "openai", "base_url": "http://x", "models": []}
    monkeypatch.setattr(web, "_own_mode", lambda: True)
    monkeypatch.setattr(providers, "get", lambda pid: prov if pid == "p1" else None)
    monkeypatch.setattr(providers, "catalog", lambda: [{"uid": UID_A, "available": "ok"}, {"uid": UID_B, "available": "ok"}])

    def fake_stream(p, model, messages, tools=None, should_stop=None):
        system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
        yield "text", ("merged by " + model) if "combine two answers" in system else ("answer from " + model)
    monkeypatch.setattr(providers, "stream_chat", fake_stream)
    web.app.config["TESTING"] = True
    return web.app.test_client()


def _events(resp):
    out = []
    for line in resp.get_data(as_text=True).splitlines():
        if line.startswith("data:"):
            out.append(json.loads(line[5:]))
    return out


def _lanes(events):
    lanes = {}
    for ev in events:
        if ev.get("type") == "text":
            lanes[ev.get("model")] = lanes.get(ev.get("model"), "") + ev["text"]
    return lanes


def test_side_by_side_streams_both_models(client):
    resp = client.post("/api/chat", json={"message": "hi", "mode": "side-by-side", "modality": "text",
                                          "model_id": UID_A, "model_id_b": UID_B})
    lanes = _lanes(_events(resp))
    assert lanes == {"a": "answer from model-one", "b": "answer from model-two"}


def test_battle_hides_names_until_the_vote(client):
    events = _events(client.post("/api/chat", json={"message": "hi", "mode": "battle", "modality": "text"}))
    meta = next(e for e in events if e.get("type") == "meta")
    assert meta["dual"] is True and not meta["names"]
    chat_id = next(e for e in events if e.get("type") == "done")["chat_id"]
    assert set(_lanes(events)) == {"a", "b"}
    vote = client.post(f"/api/chats/{chat_id}/vote", json={"value": "model_a"}).get_json()
    assert vote["ok"] and vote["local"]
    assert {vote["names"]["a"].split(" · ")[0], vote["names"]["b"].split(" · ")[0]} == {"model-one", "model-two"}


def test_merge_adds_a_combined_lane(client):
    events = _events(client.post("/api/chat", json={"message": "hi", "mode": "merge", "modality": "text",
                                                    "model_id": UID_A, "model_id_b": UID_B}))
    assert _lanes(events)["m"] == "merged by model-one"


def test_battle_needs_two_models(client, monkeypatch):
    monkeypatch.setattr(providers, "catalog", lambda: [{"uid": UID_A, "available": "ok"}])
    resp = client.post("/api/chat", json={"message": "hi", "mode": "battle", "modality": "text"})
    assert resp.status_code == 400 and "two models" in resp.get_json()["error"]
