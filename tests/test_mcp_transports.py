"""MCP transports (v1.7.0): protocol negotiation, session expiry, legacy HTTP+SSE,
and the connector presets/URL entries, against small local fake servers."""
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from arena import connectors
from arena.tools.mcp import PROTOCOL_VERSION, McpHttpClient, McpSseClient

TOOLS = [{"name": "debug_get_state", "description": "State", "inputSchema": {"type": "object", "properties": {}}}]


def result_for(body):
    method = body.get("method")
    if method == "initialize":
        return {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        return {"content": [{"type": "text", "text": "état: stopped"}]}
    return {}


class HttpMcp(BaseHTTPRequestHandler):
    log = []
    sessions = {"s1"}

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        HttpMcp.log.append((body.get("method"), self.headers.get("Mcp-Session-Id"), self.headers.get("MCP-Protocol-Version")))
        if body.get("method") != "initialize" and self.headers.get("Mcp-Session-Id") not in HttpMcp.sessions:
            self.send_response(404)
            self.end_headers()
            return
        if "id" not in body:
            self.send_response(202)
            self.end_headers()
            return
        data = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result_for(body)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Mcp-Session-Id", sorted(HttpMcp.sessions)[-1])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class SseMcp(BaseHTTPRequestHandler):
    """Legacy transport like x64dbg's: an endless, non-chunked event stream."""
    outbox: "queue.Queue[str]" = queue.Queue()

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b"event: endpoint\ndata: /message?sessionId=abc\n\n")  # far below 512 bytes
        self.wfile.flush()
        while True:
            try:
                item = SseMcp.outbox.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self.wfile.write(f"event: message\ndata: {item}\n\n".encode())
                self.wfile.flush()
            except OSError:
                return

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.path.startswith("/message?sessionId=abc")
        self.send_response(202)
        self.end_headers()
        if "id" in body:
            SseMcp.outbox.put(json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result_for(body)}))


def serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_http_negotiates_version_and_sends_it_back():
    HttpMcp.log.clear()
    srv = serve(HttpMcp)
    try:
        c = McpHttpClient(f"http://127.0.0.1:{srv.server_address[1]}/mcp")
        assert c.start(timeout=5), c.last_error
        assert c.protocol_version == "2025-03-26" and [t["name"] for t in c.tools] == ["debug_get_state"]
        assert HttpMcp.log[0] == ("initialize", None, None)
        assert all(v == "2025-03-26" for m, _, v in HttpMcp.log[1:])
        assert c.call_tool("debug_get_state", {}) == "état: stopped"
        c.stop()
    finally:
        srv.shutdown()


def test_http_reopens_an_expired_session_once():
    HttpMcp.log.clear()
    srv = serve(HttpMcp)
    try:
        c = McpHttpClient(f"http://127.0.0.1:{srv.server_address[1]}/mcp")
        assert c.start(timeout=5)
        HttpMcp.sessions = {"s2"}  # server restarted: the old session is gone
        assert c.call_tool("debug_get_state", {}) == "état: stopped"
        assert c.session_id == "s2" and [m for m, *_ in HttpMcp.log].count("initialize") == 2
    finally:
        HttpMcp.sessions = {"s1"}
        srv.shutdown()


def test_legacy_sse_transport_and_prompt_stop():
    srv = serve(SseMcp)
    try:
        c = McpSseClient(f"http://127.0.0.1:{srv.server_address[1]}/sse")
        assert c.start(timeout=5), c.last_error
        assert c.post_url.endswith("/message?sessionId=abc") and len(c.tools) == 1
        assert c.call_tool("debug_get_state", {}, timeout=5) == "état: stopped"
        t0 = time.time()
        c.stop()
        assert time.time() - t0 < 2  # used to deadlock closing the stream the listener reads
    finally:
        srv.shutdown()


def test_sse_server_without_endpoint_event_fails_cleanly():
    srv = serve(HttpMcp)  # answers GET with 501: not an SSE server
    try:
        c = McpSseClient(f"http://127.0.0.1:{srv.server_address[1]}/sse")
        assert c.start(timeout=3) is False and c.last_error
    finally:
        srv.shutdown()


def test_transport_detection():
    norm = connectors.normalize_server_entry
    assert norm("a", {"url": "http://h:3000/sse"})["transport"] == "sse"
    assert norm("a", {"url": "http://h:3000/mcp"})["transport"] == "http"
    assert norm("a", {"url": "http://h/sse", "type": "http"})["transport"] == "http"
    assert norm("a", {"url": "http://h/x", "type": "sse"})["transport"] == "sse"
    assert norm("a", {"command": "npx", "args": ["x"]})["transport"] == "stdio"


def test_add_url_connector_with_headers(tmp_path):
    mgr = connectors.ConnectorManager(lambda: tmp_path, config_path=tmp_path / "mcp.json")
    mgr.add_cli("x64", "http://127.0.0.1:3000/mcp", env={"Authorization": "Bearer t"})
    raw = json.loads((tmp_path / "mcp.json").read_text())["mcpServers"]["x64"]
    assert raw == {"url": "http://127.0.0.1:3000/mcp", "headers": {"Authorization": "Bearer t"}}
    listed = mgr.list()
    server = next(s for s in listed["servers"] if s["name"] == "x64")
    assert "Bearer t" not in json.dumps(listed) and server["transport"] == "http"


def test_stdio_args_can_reference_the_entrys_own_env(tmp_path, monkeypatch):
    seen = {}

    class FakeStdio:
        def __init__(self, command, env=None, cwd=None):
            seen.update(command=command, env=env)
            self.process, self.tools, self.last_error = None, [], "fake"

        def start(self, timeout=30):
            return False

    monkeypatch.setattr(connectors, "McpStdioClient", FakeStdio)
    mgr = connectors.ConnectorManager(lambda: tmp_path, config_path=tmp_path / "mcp.json")
    mgr.add_entry("stripe", {"command": "npx", "args": ["--api-key=${STRIPE_SECRET_KEY}"],
                             "env": {"STRIPE_SECRET_KEY": "sk_test_1"}})
    mgr.connect("stripe", timeout=1)
    assert seen["command"] == ["npx", "--api-key=sk_test_1"]


def test_presets_build_and_have_unique_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(connectors, "CONFIG_DIR", tmp_path)
    presets = connectors.official_presets(Path("."))
    ids = [p["id"] for p in presets]
    assert len(ids) == len(set(ids)) and len(ids) >= 30
    for wanted in ("blender", "godot", "unity", "x64dbg", "ghidra", "ida", "figma", "obsidian", "notion"):
        assert wanted in ids
    values = {"token": "t", "api_key": "k", "dsn": "postgresql://x", "site": "https://x.atlassian.net", "email": "e",
              "url": "https://mcp.example.com/mcp", "client_id": "abc123"}
    for p in presets:
        name, entry = connectors.build_preset_entry(p["id"], Path("."), values)
        server = connectors.normalize_server_entry(name, entry)
        assert server["transport"] in ("stdio", "http", "sse") and (server["command"] or server["url"])
    x64 = connectors.build_preset_entry("x64dbg", Path("."), {"token": "abc"})[1]
    assert x64["url"].endswith(":3000/mcp") and x64["headers"] == {"Authorization": "Bearer abc"}


def test_client_offers_the_newest_protocol():
    assert PROTOCOL_VERSION == "2025-06-18"


def test_app_detection_uses_path_then_install_folders(tmp_path, monkeypatch):
    exe = tmp_path / "Blender Foundation" / "Blender 4.5" / "blender.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    monkeypatch.setattr(connectors.shutil, "which", lambda name: None)
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    assert connectors.detect_app("blender") == str(exe)
    assert connectors.detect_app("not-a-preset") == ""
    monkeypatch.setattr(connectors.shutil, "which", lambda name: "C:/bin/godot.exe" if name == "godot" else None)
    assert connectors.detect_app("godot") == "C:/bin/godot.exe"
    pub = next(p for p in connectors.ConnectorManager(lambda: tmp_path, tmp_path / "m.json").list()["presets"]
               if p["id"] == "blender")
    assert pub["detectable"] is True and pub["found"] == str(exe)
