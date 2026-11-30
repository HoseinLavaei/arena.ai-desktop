"""A picture arena.ai made but never streamed still reaches the chat, and is never re-requested."""
import json

import arena.web.app as web


def _drain(gen):
    events = []
    try:
        while True:
            events.append(next(gen))
    except StopIteration as done:
        return events, done.value


def _session(status, attachments, why=None):
    return {"messages": [
        {"role": "user", "content": "a red bicycle", "createdAt": "1"},
        {"role": "assistant", "content": "", "status": status, "failureReason": why,
         "experimental_attachments": attachments, "createdAt": "2"}]}


def _setup(monkeypatch, session):
    monkeypatch.setattr(web, "_arena_get_json", lambda *a, **k: (session, None, 200))
    monkeypatch.setattr(web, "_save_media", lambda m, lane, conv: iter(()))
    monkeypatch.setattr(web, "_same_prompt", lambda a, b: True)


def test_image_from_arenas_copy_is_shown(monkeypatch):
    _setup(monkeypatch, _session("success", [{"contentType": "image/png", "url": "https://x/y.png"}]))
    events, result = _drain(web._recover_media({"eval_id": "e", "modality": "image"}, "a red bicycle"))
    assert result == (True, None)
    media = [json.loads(e[5:]) for e in events if '"media"' in e]
    assert media[0]["url"] == "https://x/y.png" and media[0]["model"] == "a"


def test_failed_generation_reports_arenas_reason(monkeypatch):
    _setup(monkeypatch, _session("failed", [], "The generation failed"))
    _events, result = _drain(web._recover_media({"eval_id": "e", "modality": "image"}, "a red bicycle"))
    assert result == (False, "The generation failed")


def test_media_is_kept_for_the_chat_history_even_without_a_folder(monkeypatch):
    monkeypatch.setattr(web, "_chosen_ws", lambda: None)
    conv = {}
    for lane in ("a", "a", "b"):
        _drain(web._save_media({"url": f"https://x/{lane}.png", "kind": "image"}, lane, conv))
    assert conv["media_items"] == {"a": [{"url": "https://x/a.png", "kind": "image"}],
                                   "b": [{"url": "https://x/b.png", "kind": "image"}]}
