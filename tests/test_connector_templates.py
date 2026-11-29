"""v1.8.0 MCP templates: hosted servers via mcp-remote, runtime checks."""
from pathlib import Path

import pytest

from arena import connectors


def _manager(tmp_path):
    return connectors.ConnectorManager(lambda: tmp_path, tmp_path / "mcp.json")


def test_issue_19_tripo_and_higgsfield_are_hosted_templates(tmp_path):
    presets = {p["id"]: p for p in _manager(tmp_path).list()["presets"]}
    # Tripo's MCP server is the tripo-mcp package; it drives Tripo's Blender add-on.
    # (studio.tripo3d.ai/mcp is the setup web page, not an MCP endpoint.)
    assert presets["tripo"]["needs"] == ["uv"] and presets["tripo"]["category"] == "Design & 3D"
    assert connectors.build_preset_entry("tripo", tmp_path, {})[1] == {
        "command": "uvx", "args": ["tripo-mcp"], "description": presets["tripo"]["description"], "x-arena-preset": "tripo"}
    # Higgsfield signs in through the browser via mcp-remote.
    assert presets["higgsfield"]["auth"] == "oauth" and presets["higgsfield"]["needs"] == ["node"]
    entry = connectors.build_preset_entry("higgsfield", tmp_path, {})[1]
    assert entry["args"] == ["-y", "mcp-remote", "https://mcp.higgsfield.ai/mcp"]


def test_claude_style_connectors_are_all_there_with_logos(tmp_path):
    presets = {p["id"]: p for p in _manager(tmp_path).list()["presets"]}
    for pid in ("canva", "linear", "notion_remote", "slack_remote", "hubspot", "airwallex", "apollo", "clay",
                "docusign", "expensify", "gusto", "guru", "intercom", "mailchimp", "monday", "paypal", "ramp",
                "similarweb", "square", "stripe_remote", "tiktok_ads", "trello", "wix", "xero", "zapier", "zoom",
                "cloudflare", "githits", "metricool", "shopify", "gmail_remote", "gcal_remote", "gdrive_remote",
                "gcal", "magic21st", "blender"):
        assert presets[pid]["logo_url"].startswith("https://www.google.com/s2/favicons?domain="), pid
    assert len(presets) >= 90


def test_own_app_sign_in_writes_client_file_not_command_line(tmp_path, monkeypatch):
    monkeypatch.setattr(connectors, "CONFIG_DIR", tmp_path)
    with pytest.raises(ValueError, match="client ID"):
        connectors.build_preset_entry("hubspot", tmp_path, {})
    with pytest.raises(ValueError, match="client ID"):
        connectors.build_preset_entry("hubspot", tmp_path, {"client_id": "x&calc"})
    entry = connectors.build_preset_entry("hubspot", tmp_path, {"client_id": "abc-123", "client_secret": "s3cret"})[1]
    path = tmp_path / "mcp-oauth" / "hubspot.json"
    assert entry["args"][-2:] == ["--static-oauth-client-info", f"@{path}"]
    assert "s3cret" not in " ".join(entry["args"])
    import json
    assert json.loads(path.read_text()) == {"client_id": "abc-123", "redirect_uris": [connectors.OAUTH_CALLBACK],
                                            "client_secret": "s3cret"}


def test_api_key_template_uses_a_bearer_header(tmp_path):
    entry = connectors.build_preset_entry("stripe_remote", tmp_path, {"token": "rk_test_1"})[1]
    assert entry["url"] == "https://mcp.stripe.com/" and entry["headers"] == {"Authorization": "Bearer rk_test_1"}


def test_every_template_builds_and_ids_are_unique(tmp_path):
    presets = connectors.official_presets(tmp_path)
    ids = [p["id"] for p in presets]
    assert len(ids) == len(set(ids))
    for preset in presets:
        assert connectors.preset_needs(preset) in ([], ["node"], ["uv"], ["docker"])
        for field in preset.get("Fields", []):
            assert field.get("key") and field.get("label")


@pytest.mark.parametrize("url", ["not a url", "https://x.com/mcp&calc.exe x", "https://x.com/\"&calc", "https://x.com/%PATH%",
                                 "https://x.com/a|b", "https://x.com/a^b", "file:///C:/x", "https://x.com/a<b"])
def test_remote_template_rejects_unsafe_urls(tmp_path, url):
    with pytest.raises(ValueError, match="https://"):
        connectors.build_preset_entry("linear", tmp_path, {"url": url})


def test_custom_hosted_mcp_is_named_after_the_host_and_can_repeat(tmp_path):
    mgr = _manager(tmp_path)
    first = mgr.install_preset("remote_custom", {"url": "https://mcp.example.com/mcp"})
    second = mgr.install_preset("remote_custom", {"url": "https://tools.other.dev/sse", "name": "Other Tools"})
    assert first["name"] == "example" and second["name"] == "other_tools"
    custom = next(p for p in mgr.list()["presets"] if p["id"] == "remote_custom")
    assert custom["installed"] is False  # a template you can add many times


def test_runtime_status_and_missing_runtimes(tmp_path, monkeypatch):
    monkeypatch.setattr(connectors, "_RUNTIME_DIRS", {})
    monkeypatch.setattr(connectors.shutil, "which", lambda name: "C:/node/npx.cmd" if name == "npx" else None)
    status = connectors.runtime_status()
    assert status["node"]["found"] and not status["uv"]["found"] and not status["docker"]["found"]
    payload = _manager(tmp_path).list()
    presets = {p["id"]: p for p in payload["presets"]}
    assert payload["runtimes"]["uv"]["found"] == ""
    assert presets["git"]["missing"] == ["uv"]
    assert presets["memory"]["missing"] == []
    assert presets["linear"]["missing"] == [] and presets["tripo"]["missing"] == ["uv"]
    assert presets["home_assistant"]["needs"] == [] and presets["home_assistant"]["kind"] == "url"


def _fake_windows(monkeypatch, tools):
    from arena import components
    monkeypatch.setattr(components, "_is_windows", lambda: True)
    monkeypatch.setattr(components.shutil, "which", lambda name: f"C:/bin/{name}.exe" if name in tools else None)
    calls = []
    monkeypatch.setattr(components.subprocess, "Popen", lambda args, **kw: calls.append(args))
    return calls


def test_install_runtime_only_accepts_known_ids(monkeypatch):
    with pytest.raises(ValueError, match="Unknown runtime"):
        connectors.install_runtime("rm -rf")


def test_install_runtime_prefers_winget(monkeypatch):
    calls = _fake_windows(monkeypatch, {"winget", "choco", "powershell"})
    assert connectors.install_runtime("uv")["method"] == "winget"
    assert calls == [["winget", "install", "-e", "--id", "astral-sh.uv",
                      "--accept-source-agreements", "--accept-package-agreements"]]


def test_install_runtime_falls_back_to_chocolatey_with_uac(monkeypatch):
    calls = _fake_windows(monkeypatch, {"choco"})
    assert connectors.install_runtime("docker")["method"] == "choco"
    assert "Start-Process choco -Verb RunAs" in calls[0][-1] and "docker-desktop" in calls[0][-1]


def test_install_runtime_asks_how_when_nothing_is_automatic(monkeypatch):
    calls = _fake_windows(monkeypatch, {"powershell"})
    first = connectors.install_runtime("uv")
    assert first["choose"] == ["powershell", "browser"] and calls == []
    assert connectors.install_runtime("uv", "powershell")["method"] == "powershell"
    assert calls[0][-1] == "irm https://astral.sh/uv/install.ps1 | iex"
    assert connectors.install_runtime("uv", "browser")["open_url"].startswith("https://docs.astral.sh/uv")
    with pytest.raises(ValueError, match="not available"):
        connectors.install_runtime("uv", "winget")


def test_install_runtime_without_any_tool_opens_the_download(monkeypatch):
    _fake_windows(monkeypatch, set())
    assert connectors.install_runtime("node")["open_url"] == "https://nodejs.org/en/download"


def test_runtime_routes(tmp_path, monkeypatch):
    from arena.web.app import app
    client = app.test_client()
    body = client.get("/api/connectors/runtimes").get_json()
    assert body["ok"] and set(body["runtimes"]) == {"node", "uv", "docker"}
    bad = client.post("/api/connectors/runtimes/nope/install", json={})
    assert bad.status_code == 400


def test_custom_hosted_mcp_needs_a_url(tmp_path):
    with pytest.raises(ValueError, match="https://"):
        connectors.build_preset_entry("remote_custom", tmp_path, {})


def test_cmd_launcher_quotes_every_argument(monkeypatch):
    from arena.tools.mcp import McpStdioClient
    monkeypatch.setattr("arena.tools.mcp.os.name", "nt")
    monkeypatch.setattr("arena.tools.mcp.shutil.which", lambda name: r"C:\Program Files\nodejs\npx.cmd")
    monkeypatch.setenv("COMSPEC", r"C:\Windows\system32\cmd.exe")
    line = McpStdioClient._resolved_command(["npx", "-y", "mcp-remote", "https://x.com/mcp?a=1&b=2", "C:\\dir\\"])
    assert line == (r'C:\Windows\system32\cmd.exe /d /s /c ""C:\Program Files\nodejs\npx.cmd" "-y" "mcp-remote" '
                    r'"https://x.com/mcp?a=1&b=2" "C:\dir\\""')
    for bad in ('a"&calc', "%COMSPEC%", "a\nb"):
        with pytest.raises(ValueError, match="unsafe"):
            McpStdioClient._resolved_command(["npx", bad])


def test_non_cmd_launch_is_unchanged(monkeypatch):
    from arena.tools.mcp import McpStdioClient
    monkeypatch.setattr("arena.tools.mcp.shutil.which", lambda name: "/usr/bin/uvx")
    assert McpStdioClient._resolved_command(["uvx", "a&b"]) == ["/usr/bin/uvx", "a&b"]


def test_runtime_found_outside_path_is_added_to_path(tmp_path, monkeypatch):
    pkg = tmp_path / "Microsoft" / "WinGet" / "Packages" / "astral-sh.uv_Microsoft.Winget.Source_x"
    pkg.mkdir(parents=True)
    (pkg / "uvx.exe").write_text("")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("PATH", "C:/nothing")
    monkeypatch.setattr(connectors.shutil, "which", lambda name: None)
    assert connectors.find_runtime("uvx") == str(pkg / "uvx.exe")
    assert connectors.os.environ["PATH"].startswith(str(pkg))


def test_added_servers_carry_template_name_and_logo(tmp_path):
    mgr = _manager(tmp_path)
    mgr.install_preset("linear", {})
    mgr.install_preset("memory", {})
    rows = {s["name"]: s for s in mgr.list()["servers"]}
    assert rows["linear"]["title"] == "Linear" and "linear.app" in rows["linear"]["logo_url"] and rows["linear"]["hosted"]
    assert rows["memory"]["title"] == "Memory" and rows["memory"]["logo_url"] and not rows["memory"]["hosted"]


def test_mcp_processes_open_no_console_window(monkeypatch):
    from arena.tools import mcp
    seen = {}
    monkeypatch.setattr(mcp.os, "name", "nt")
    monkeypatch.setattr(mcp.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(mcp.shutil, "which", lambda name: "C:/bin/tool.exe")

    def fake_popen(args, **kw):
        seen.update(kw)
        raise OSError("stop here")
    monkeypatch.setattr(mcp.subprocess, "Popen", fake_popen)
    assert mcp.McpStdioClient(["tool"]).start(timeout=1) is False
    assert seen["creationflags"] == 0x08000000
