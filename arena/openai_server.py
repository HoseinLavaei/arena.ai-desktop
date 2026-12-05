"""Local OpenAI-compatible endpoint (v1.7.0, issue #17).

IDEs and tools that speak the OpenAI API (Continue, Cline, Open WebUI, Zed,
scripts using the openai package ...) point at http://127.0.0.1:<port>/v1
with the key shown in Settings, and reach the user's own providers and, when
signed in, Arena's Direct models through this app.

Listens on 127.0.0.1 only, requires the bearer key on every /v1 call, and
refuses other Host headers (DNS rebinding).  The backend is two callbacks so
this file knows nothing about Arena or providers:

  models_fn() -> [{"id", "owned_by"}]
  chat_fn(body, session_id) -> iterator of (kind, value) events, kind in
      text | reasoning | tool_calls | usage; raises an exception with a
      .status attribute for HTTP errors.
"""
from __future__ import annotations

import hmac
import json
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

MAX_BODY = 8 * 1024 * 1024


class _Handler(BaseHTTPRequestHandler):
    server_version = "ArenaDesktopOpenAI/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep the console quiet
        pass

    @property
    def owner(self) -> "OpenAIServer":
        return self.server.owner  # type: ignore[attr-defined]

    def _send(self, code: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, code: int, message: str, etype: str = "invalid_request_error") -> None:
        self._send(code, {"error": {"message": message, "type": etype, "code": code}})

    def _guard(self) -> bool:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in ("127.0.0.1", "localhost", "::1"):
            self._error(403, "Unknown host")
            return False
        if self.path.split("?")[0] in ("/", "/health"):
            return True
        auth = self.headers.get("Authorization") or ""
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else (self.headers.get("x-api-key") or "")
        if not hmac.compare_digest(token.encode(), (self.owner.key or "").encode()) or not self.owner.key:
            self._error(401, "Invalid API key. Copy it from Arena Desktop → Settings → AI providers.",
                        "authentication_error")
            return False
        return True

    def do_GET(self):  # noqa: N802
        if not self._guard():
            return
        path = self.path.split("?")[0].rstrip("/")
        if path in ("", "/health"):
            self._send(200, {"status": "ok", "service": "arena-desktop"})
        elif path in ("/v1/models", "/models"):
            now = int(time.time())
            data = [{"id": m["id"], "object": "model", "created": now, "owned_by": m.get("owned_by", "")}
                    for m in self.owner.models_fn()]
            self._send(200, {"object": "list", "data": data})
        else:
            self._error(404, f"Unknown path {path}. Valid: GET /v1/models, POST /v1/chat/completions, GET /health")

    def do_POST(self):  # noqa: N802
        if not self._guard():
            return
        path = self.path.split("?")[0].rstrip("/")
        if path not in ("/v1/chat/completions", "/chat/completions"):
            self._error(404, f"Unknown path {path}. Valid: GET /v1/models, POST /v1/chat/completions, GET /health")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            self._error(413 if length > MAX_BODY else 400, "Request body missing or too large")
            return
        try:
            body = json.loads(self.rfile.read(length))
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            self._error(400, "Body must be a JSON object")
            return
        session = (self.headers.get("X-Session-Id") or self.headers.get("x-codex-session-id")
                   or self.headers.get("X-Conversation-Id") or "").strip()[:200]
        try:
            events = self.owner.chat_fn(body, session)
        except Exception as e:  # noqa: BLE001 - becomes an OpenAI-style error
            self._error(int(getattr(e, "status", 0) or 502), str(e), "upstream_error")
            return
        model = str(body.get("model") or "")
        if body.get("stream"):
            self._stream(events, model)
        else:
            self._complete(events, model)

    def _complete(self, events: Iterator[Tuple[str, Any]], model: str) -> None:
        text, reasoning, calls, usage = [], [], [], {}
        try:
            for kind, value in events:
                if kind == "text":
                    text.append(value)
                elif kind == "reasoning":
                    reasoning.append(value)
                elif kind == "tool_calls":
                    calls = value
                elif kind == "usage":
                    usage = value
        except Exception as e:  # noqa: BLE001 - becomes an OpenAI-style error
            self._error(int(getattr(e, "status", 0) or 502), str(e), "upstream_error")
            return
        message: Dict[str, Any] = {"role": "assistant", "content": "".join(text) or None}
        if reasoning:
            message["reasoning_content"] = "".join(reasoning)
        if calls:
            message["tool_calls"] = calls
        self._send(200, {"id": "chatcmpl-" + uuid.uuid4().hex[:24], "object": "chat.completion",
                         "created": int(time.time()), "model": model,
                         "choices": [{"index": 0, "message": message,
                                      "finish_reason": "tool_calls" if calls else "stop"}],
                         "usage": _usage(usage)})

    def _stream(self, events: Iterator[Tuple[str, Any]], model: str) -> None:
        cid, created = "chatcmpl-" + uuid.uuid4().hex[:24], int(time.time())

        def chunk(delta: Dict[str, Any], finish: Optional[str] = None, usage=None) -> bytes:
            obj: Dict[str, Any] = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                                   "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            if usage:
                obj["usage"] = _usage(usage)
            return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8")

        try:
            first = next(events, None)
        except Exception as e:  # noqa: BLE001 - nothing sent yet: a normal HTTP error
            self._error(int(getattr(e, "status", 0) or 502), str(e), "upstream_error")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        usage, calls = {}, []
        try:
            self.wfile.write(chunk({"role": "assistant", "content": ""}))
            pending = [first] if first is not None else []
            for kind, value in _chain(pending, events):
                if kind == "text":
                    self.wfile.write(chunk({"content": value}))
                elif kind == "reasoning":
                    self.wfile.write(chunk({"reasoning_content": value}))
                elif kind == "tool_calls":
                    calls = value
                    self.wfile.write(chunk({"tool_calls": [dict(c, index=i) for i, c in enumerate(value)]}))
                elif kind == "usage":
                    usage = value
                self.wfile.flush()
            self.wfile.write(chunk({}, "tool_calls" if calls else "stop", usage or None))
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:  # noqa: BLE001 - headers are out: report in-stream like OpenAI does
            err = {"error": {"message": str(e), "type": "upstream_error", "code": getattr(e, "status", 502)}}
            self.wfile.write(f"data: {json.dumps(err)}\n\n".encode("utf-8"))
        self.wfile.write(b"data: [DONE]\n\n")


class _Server(ThreadingHTTPServer):
    # Windows: SO_REUSEADDR lets another process bind the same port silently, so it stays off there.
    # Linux/macOS: it lets us rebind right after stop() while old sockets sit in TIME_WAIT.
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True


def _chain(first: List[Tuple[str, Any]], rest: Iterator[Tuple[str, Any]]):
    yield from first
    yield from rest


def _usage(u: Dict[str, Any]) -> Dict[str, int]:
    u = u or {}
    prompt = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
    completion = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
    return {"prompt_tokens": prompt, "completion_tokens": completion,
            "total_tokens": int(u.get("total_tokens") or prompt + completion)}


class OpenAIServer:
    def __init__(self, *, models_fn: Callable[[], List[Dict[str, Any]]],
                 chat_fn: Callable[[Dict[str, Any], str], Iterator[Tuple[str, Any]]]):
        self.models_fn, self.chat_fn = models_fn, chat_fn
        self.key: str = ""
        self.port: Optional[int] = None
        self.error: Optional[str] = None
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def start(self, port: int, key: str) -> bool:
        with self._lock:
            if self._httpd is not None:
                return True
            self.key, self.error = key, None
            try:
                httpd = _Server(("127.0.0.1", int(port)), _Handler)
            except OSError as e:
                self.error = f"Port {port} is not available: {e.strerror or e}"
                return False
            httpd.owner = self  # type: ignore[attr-defined]
            self._httpd, self.port = httpd, httpd.server_address[1]
            threading.Thread(target=httpd.serve_forever, name="openai-endpoint", daemon=True).start()
            return True

    def stop(self) -> None:
        with self._lock:
            httpd, self._httpd, self.port = self._httpd, None, None
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
