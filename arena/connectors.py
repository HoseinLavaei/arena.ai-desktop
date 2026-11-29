"""
MCP connector configuration and runtime for Arena Desktop.

Connectors are stored in the de-facto ``mcpServers`` JSON format used by MCP
clients.  This version runs STDIO servers locally; remote URL entries are
recognised and reported as unsupported instead of being silently dropped.
Secrets belong only in the user's profile file and are masked in API output.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from arena.config import CONFIG_DIR, ensure_config_dir
from arena.tools.mcp import McpStdioClient

MCP_CONFIG_FILE = CONFIG_DIR / "mcp.json"
_SERVER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SECRET_KEY_RE = re.compile(r"(token|secret|password|passwd|api[-_]?key|auth|credential)", re.I)
_ENV_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}|\$([A-Za-z_][A-Za-z0-9_]*)")


def _config_path(path: Optional[Path] = None) -> Path:
    return Path(path).expanduser() if path else MCP_CONFIG_FILE


def ensure_config_file(path: Optional[Path] = None) -> Path:
    target = _config_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        data = {
            "_arenaPersonalHelp": (
                "Add STDIO MCP servers under mcpServers. Each server needs command, "
                "optional args/env/cwd, and may set disabled=true. Example: "
                "{\"filesystem\":{\"command\":\"npx\",\"args\":[\"-y\","
                "\"@modelcontextprotocol/server-filesystem\",\"C:\\\\Projects\"]}}"
            ),
            "mcpServers": {},
        }
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def read_config(path: Optional[Path] = None) -> Dict[str, Any]:
    target = ensure_config_file(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{target} is not valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{target} must contain a JSON object")
    servers = data.get("mcpServers")
    if servers is None:
        # Some clients use "servers" as the root key.  Normalise on read, but
        # keep writes in the widely used mcpServers form.
        servers = data.get("servers") if isinstance(data.get("servers"), dict) else {}
        data["mcpServers"] = servers
    if not isinstance(servers, dict):
        raise ValueError("mcpServers must be a JSON object")
    return data


def save_config(data: Dict[str, Any], path: Optional[Path] = None) -> Path:
    target = _config_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data.get("mcpServers"), dict):
        data["mcpServers"] = {}
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    return target


def validate_server_name(name: str) -> str:
    value = (name or "").strip()
    if not _SERVER_NAME_RE.fullmatch(value):
        raise ValueError("Connector name may contain letters, digits, dot, dash and underscore (max 64).")
    return value


def _sanitize_alias_part(value: str) -> str:
    out = re.sub(r"[^a-z0-9_-]+", "_", str(value or "").lower()).strip("_-")
    return (out or "server")[:48]


def expand_env_value(value: Any, environ: Optional[Dict[str, str]] = None) -> str:
    env = os.environ if environ is None else environ

    def repl(match: re.Match) -> str:
        name = match.group(1) or match.group(3)
        default = match.group(2) or ""
        return str(env.get(name, default))

    return _ENV_REF_RE.sub(repl, str(value))


def expand_env(env: Optional[Dict[str, Any]]) -> Dict[str, str]:
    return {str(k): expand_env_value(v) for k, v in (env or {}).items()}


def mask_env(env: Optional[Dict[str, Any]]) -> Dict[str, str]:
    masked = {}
    for key, value in (env or {}).items():
        text = str(value)
        if _SECRET_KEY_RE.search(str(key)) or _ENV_REF_RE.search(text):
            masked[str(key)] = "••••••" if text else ""
        else:
            masked[str(key)] = text
    return masked


def _mask_command_display(parts: Iterable[str]) -> str:
    display = []
    previous_secret = False
    for part in parts:
        text = str(part)
        if previous_secret:
            display.append("••••••")
            previous_secret = False
            continue
        if re.search(r"(token|secret|password|api[-_]?key|auth)", text, re.I) and "=" in text:
            key, _value = text.split("=", 1)
            display.append(f"{key}=••••••")
            continue
        if re.fullmatch(r"--[A-Za-z0-9_-]*(token|secret|password|api[-_]?key|auth)[A-Za-z0-9_-]*", text, re.I):
            display.append(text)
            previous_secret = True
            continue
        display.append(text)
    try:
        return subprocess.list2cmdline(display) if os.name == "nt" else shlex.join(display)
    except Exception:
        return " ".join(display)


def parse_cli_command(command_line: str) -> Tuple[str, List[str]]:
    text = (command_line or "").strip()
    if not text:
        raise ValueError("Enter an MCP server command.")
    if os.name == "nt":
        parts = [part.strip("\"'") for part in shlex.split(text, posix=False)]
    else:
        parts = shlex.split(text)
    parts = [part for part in parts if part]
    if not parts:
        raise ValueError("Enter an MCP server command.")
    return parts[0], parts[1:]


def normalize_server_entry(name: str, raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Connector {name!r} must be a JSON object")
    transport_raw = str(raw.get("type") or raw.get("transport") or "").lower()
    url = raw.get("url") or raw.get("uri")
    command = raw.get("command") or raw.get("cmd")
    if transport_raw == "sse" or (url and not command and transport_raw not in ("http", "streamable-http", "streamable_http")
                                  and str(url).split("?")[0].rstrip("/").lower().endswith("/sse")):
        transport = "sse"  # legacy HTTP+SSE servers (GET /sse, then POST to the announced endpoint)
    elif (url and not command) or transport_raw in ("streamable-http", "streamable_http", "http"):
        transport = "http"
    else:
        transport = "stdio"
    args = raw.get("args") or []
    if isinstance(args, str):
        args = [args]
    if not isinstance(args, list):
        raise ValueError(f"Connector {name!r}: args must be an array")
    env = raw.get("env") or raw.get("envs") or {}
    if not isinstance(env, dict):
        raise ValueError(f"Connector {name!r}: env must be an object")
    enabled = not bool(raw.get("disabled", False))
    if "enabled" in raw:
        enabled = bool(raw.get("enabled"))
    preset = raw.get("x-arena-preset") or raw.get("preset")
    return {
        "name": name,
        "raw": raw,
        "transport": transport,
        "command": str(command) if command else None,
        "args": [str(arg) for arg in args],
        "url": str(url) if url else None,
        "headers": {str(k): str(v) for k, v in (raw.get("headers") or {}).items()} if isinstance(raw.get("headers"), dict) else {},
        "env": {str(k): str(v) for k, v in env.items()},
        "cwd": str(raw.get("cwd")) if raw.get("cwd") else None,
        "enabled": enabled,
        "description": str(raw.get("description") or ""),
        "preset_id": str(preset) if preset else None,
        "source": "official" if preset else "custom",
    }


def configured_servers(path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    data = read_config(path)
    out: Dict[str, Dict[str, Any]] = {}
    for name, raw in (data.get("mcpServers") or {}).items():
        out[str(name)] = normalize_server_entry(str(name), raw)
    return out


def official_presets(workspace: Path) -> List[Dict[str, Any]]:
    """Built-in official/vendor MCP presets (local STDIO commands and local HTTP servers)."""
    ws = str(Path(workspace).expanduser())
    memory_file = str((CONFIG_DIR / "mcp-memory.jsonl"))
    return [
        {
            "id": "filesystem", "name": "Filesystem", "vendor": "Model Context Protocol",
            "description": "Files inside the selected workspace folder only: list, read, search and write through the official reference server.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem",
            "Fields": [{"key": "path", "label": "Folder to expose", "type": "text", "default": ws}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", v.get("path") or ws]},
        },
        {
            "id": "git", "name": "Git", "vendor": "Model Context Protocol",
            "description": "History, status, diff, branches and commits of a local Git repository.",
            "requirements": "uv (uvx), Git", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/git",
            "Fields": [{"key": "path", "label": "Repository folder", "type": "text", "default": ws}],
            "config": lambda v: {"command": "uvx", "args": ["mcp-server-git", "--repository", v.get("path") or ws]},
        },
        {
            "id": "fetch", "name": "Fetch", "vendor": "Model Context Protocol", "category": "Browser & web",
            "description": "Fetches web pages and converts them to text/Markdown for the agent.",
            "requirements": "uv (uvx)", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/fetch",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["mcp-server-fetch"]},
        },
        {
            "id": "memory", "name": "Memory", "vendor": "Model Context Protocol",
            "description": "Local long-term memory as a knowledge graph. The file is stored in the Arena Desktop profile.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/memory",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-memory"],
                                               "env": {"MEMORY_FILE_PATH": memory_file}},
        },
        {
            "id": "time", "name": "Time", "vendor": "Model Context Protocol",
            "description": "Current time and time-zone conversion.",
            "requirements": "uv (uvx)", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/time",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["mcp-server-time"]},
        },
        {
            "id": "sequential_thinking", "name": "Sequential Thinking", "vendor": "Model Context Protocol",
            "description": "Structured step-by-step reasoning and plan revisions through a dedicated tool.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/sequentialthinking",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-sequential-thinking"]},
        },
        {
            "id": "everything", "name": "Everything (demo MCP)", "vendor": "Model Context Protocol",
            "description": "Official test server for checking MCP: echo, resources, prompts and sample tools.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/modelcontextprotocol/servers/tree/main/src/everything",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-everything"]},
        },
        {
            "id": "github", "name": "GitHub", "vendor": "GitHub",
            "description": "Official GitHub MCP Server: repositories, issues, pull requests, Actions and code. Read-only is on by default.",
            "requirements": "Docker; GitHub Personal Access Token", "docs": "https://github.com/github/github-mcp-server",
            "Fields": [
                {"key": "token", "label": "GitHub Personal Access Token", "type": "password", "required": False,
                 "help": "If left empty, the GITHUB_PERSONAL_ACCESS_TOKEN environment variable is used."},
                {"key": "read_only", "label": "Read-only (recommended)", "type": "checkbox", "default": True},
            ],
            "config": lambda v: {
                "command": "docker",
                "args": ["run", "-i", "--rm", "-e", "GITHUB_PERSONAL_ACCESS_TOKEN",
                         *( ["-e", "GITHUB_READ_ONLY=1"] if v.get("read_only", True) else []),
                         "ghcr.io/github/github-mcp-server"],
                "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": v.get("token") or "${GITHUB_PERSONAL_ACCESS_TOKEN}"},
            },
        },
        {
            "id": "playwright", "name": "Playwright", "vendor": "Microsoft", "category": "Browser & web",
            "description": "Official browser MCP from Microsoft: navigation, clicks, forms, snapshots and web UI checks.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/microsoft/playwright-mcp",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@playwright/mcp@latest"]},
        },
        *software_presets(ws),
        *remote_presets(),
    ]


# Where desktop programs usually live, so a preset can say "found" before the user
# installs its add-on.  Globs under Program Files / LocalAppData; names also via PATH.
APP_LOCATIONS: Dict[str, Tuple[List[str], List[str]]] = {
    "blender": (["blender"], ["Blender Foundation/Blender*/blender.exe"]),
    "godot": (["godot", "godot4"], ["Godot*/Godot*.exe", "Programs/Godot*/Godot*.exe"]),
    "unity": (["Unity"], ["Unity/Hub/Editor/*/Editor/Unity.exe", "Unity Hub/Unity Hub.exe"]),
    "freecad": (["freecad"], ["FreeCAD*/bin/FreeCAD.exe"]),
    "ableton": ([], ["Ableton/Live*/Program/Ableton Live*.exe"]),
    "figma": ([], ["Figma/Figma.exe", "Figma/app-*/Figma.exe"]),
    "x64dbg": (["x64dbg"], ["x64dbg/release/x64/x64dbg.exe", "x64dbg/x64/x64dbg.exe"]),
    "ghidra": (["ghidraRun"], ["ghidra*/ghidraRun.bat"]),
    "ida": (["ida64", "ida"], ["IDA*/ida*.exe"]),
    "obsidian": ([], ["Obsidian/Obsidian.exe", "Programs/Obsidian/Obsidian.exe"]),
    "excel": ([], ["Microsoft Office/root/Office*/EXCEL.EXE"]),
    "chrome_devtools": (["chrome"], ["Google/Chrome/Application/chrome.exe"]),
    "browsermcp": (["chrome", "brave"], ["Google/Chrome/Application/chrome.exe", "BraveSoftware/Brave-Browser/Application/brave.exe"]),
    "vscode": (["code"], ["Programs/Microsoft VS Code/Code.exe", "Microsoft VS Code/Code.exe"]),
    "obs": (["obs64"], ["obs-studio/bin/64bit/obs64.exe"]),
    "telegram": ([], ["Telegram Desktop/Telegram.exe"]),
    "discord": ([], ["Discord/Update.exe"]),
    "minecraft": ([], ["Minecraft Launcher/MinecraftLauncher.exe", ".minecraft/launcher_profiles.json"]),
    "docker_mcp": (["docker"], ["Docker/Docker/Docker Desktop.exe"]),
}


def detect_app(preset_id: str) -> str:
    """Path of the program a preset drives, or "" when it is not found here."""
    names, globs = APP_LOCATIONS.get(preset_id, ([], []))
    for name in names:
        hit = shutil.which(name)
        if hit:
            return hit
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA")] + [os.path.expanduser("~")]
    for root in [r for r in roots if r]:
        for pattern in globs:
            hits = sorted(Path(root).glob(pattern))
            if hits:
                return str(hits[-1])  # newest version sorts last
    return ""


def _url_field(default: str, label: str = "Server URL") -> Dict[str, Any]:
    return {"key": "url", "label": label, "type": "text", "default": default}


def _http(url: str, token: str = "", header: str = "Authorization", scheme: str = "Bearer ") -> Dict[str, Any]:
    entry: Dict[str, Any] = {"url": url}
    if token:
        entry["headers"] = {header: f"{scheme}{token}"}
    return entry


def software_presets(ws: str) -> List[Dict[str, Any]]:
    """v1.7.0: MCP servers for the desktop programs and services people most
    want an AI to drive.  Most need the program's own add-on running too; the
    description says which.  Package names were checked on npm/PyPI."""
    return [
        {
            "id": "blender", "name": "Blender", "vendor": "blender-mcp (ahujasid)", "category": "Design & 3D",
            "description": "Create and change 3D scenes, objects and materials in Blender. Install the addon.py from the "
                           "project page in Blender, then press Connect in its MCP panel.",
            "requirements": "uv (uvx); Blender with the BlenderMCP add-on", "docs": "https://github.com/ahujasid/blender-mcp",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["blender-mcp"]},
        },
        {
            "id": "godot", "name": "Godot", "vendor": "godot-mcp (Coding-Solo)", "category": "Design & 3D",
            "description": "Launch the Godot editor, run projects, capture debug output and edit scenes.",
            "requirements": "Node.js (npx); Godot 4", "docs": "https://github.com/Coding-Solo/godot-mcp",
            "Fields": [{"key": "godot_path", "label": "Path to the Godot executable (optional)", "type": "text",
                        "default": "", "required": False}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@coding-solo/godot-mcp"],
                                 **({"env": {"GODOT_PATH": v["godot_path"]}} if v.get("godot_path") else {})},
        },
        {
            "id": "unity", "name": "Unity", "vendor": "MCP for Unity (Coplay)", "category": "Design & 3D",
            "description": "Scenes, GameObjects, scripts and assets in the Unity Editor. Add the MCP for Unity package "
                           "to the project and start its server (Window → MCP for Unity).",
            "requirements": "Unity with the MCP for Unity package", "docs": "https://github.com/CoplayDev/unity-mcp",
            "Fields": [_url_field("http://127.0.0.1:8080/mcp")],
            "config": lambda v: _http(v.get("url") or "http://127.0.0.1:8080/mcp"),
        },
        {
            "id": "freecad", "name": "FreeCAD", "vendor": "freecad-mcp", "category": "Design & 3D",
            "description": "Create and edit CAD models and run Python in FreeCAD. Install the FreeCAD MCP add-on first.",
            "requirements": "uv (uvx); FreeCAD with the MCP add-on", "docs": "https://github.com/neka-nat/freecad-mcp",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["freecad-mcp"]},
        },
        {
            "id": "ableton", "name": "Ableton Live", "vendor": "ableton-mcp (ahujasid)", "category": "Design & 3D",
            "description": "Tracks, clips, devices and playback in Ableton Live. Install its Remote Script first.",
            "requirements": "uv (uvx); Ableton Live with the AbletonMCP Remote Script",
            "docs": "https://github.com/ahujasid/ableton-mcp",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["ableton-mcp"]},
        },
        {
            "id": "figma", "name": "Figma (Dev Mode)", "vendor": "Figma", "category": "Design & 3D",
            "description": "Design context, variables and code for the selected frame. Turn on the Dev Mode MCP server "
                           "in the Figma desktop app (Preferences).",
            "requirements": "Figma desktop app", "docs": "https://help.figma.com/hc/en-us/articles/32132100833559",
            "Fields": [_url_field("http://127.0.0.1:3845/mcp")],
            "config": lambda v: _http(v.get("url") or "http://127.0.0.1:3845/mcp"),
        },
        {
            "id": "x64dbg", "name": "x64dbg", "vendor": "x64dbg MCP plugin", "category": "Reverse engineering",
            "description": "Debugger control: breakpoints, registers, memory, disassembly, stack and modules. Load the MCP "
                           "plugin in x64dbg and start its HTTP server (Plugins → MCP).",
            "requirements": "x64dbg with an MCP server plugin", "docs": "https://x64dbg.com",
            "Fields": [_url_field("http://127.0.0.1:3000/mcp"),
                       {"key": "token", "label": "Auth token (only if enabled in the plugin)", "type": "password",
                        "required": False}],
            "config": lambda v: _http(v.get("url") or "http://127.0.0.1:3000/mcp", v.get("token") or ""),
        },
        {
            "id": "ghidra", "name": "Ghidra", "vendor": "GhidraMCP bridge", "category": "Reverse engineering",
            "description": "Decompile functions, rename symbols and list imports/exports in Ghidra. Install the GhidraMCP "
                           "plugin in Ghidra and the bridge command on this computer.",
            "requirements": "Ghidra with the GhidraMCP plugin; its Python bridge", "docs": "https://github.com/LaurieWired/GhidraMCP",
            "Fields": [{"key": "command", "label": "Bridge command", "type": "text", "default": "bridge-mcp-ghidra"},
                       _url_field("http://127.0.0.1:8080/", "Ghidra plugin URL")],
            "config": lambda v: {"command": v.get("command") or "bridge-mcp-ghidra",
                                 "args": ["--ghidra-server", v.get("url") or "http://127.0.0.1:8080/"]},
        },
        {
            "id": "ida", "name": "IDA Pro", "vendor": "ida-pro-mcp (mrexodia)", "category": "Reverse engineering",
            "description": "Decompilation, cross-references, renaming and comments in IDA Pro. Run 'ida-pro-mcp --install' "
                           "once, then start the plugin in IDA (Edit → Plugins → MCP).",
            "requirements": "uv (uvx); IDA Pro 8.3+ with the plugin", "docs": "https://github.com/mrexodia/ida-pro-mcp",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["ida-pro-mcp"]},
        },
        {
            "id": "windows", "name": "Windows desktop", "vendor": "Windows-MCP (CursorTouch)", "category": "System",
            "description": "Open apps, click, type, read the screen and use the clipboard on this Windows PC. "
                           "Powerful: keep the permission mode on Ask.",
            "requirements": "uv (uvx); Windows 10/11", "docs": "https://github.com/CursorTouch/Windows-MCP",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["windows-mcp"]},
        },
        {
            "id": "excel", "name": "Excel", "vendor": "excel-mcp-server (negokaz)", "category": "Productivity",
            "description": "Read and write Excel workbooks: sheets, ranges, formulas and formatting.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/negokaz/excel-mcp-server",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@negokaz/excel-mcp-server"]},
        },
        {
            "id": "obsidian", "name": "Obsidian", "vendor": "mcp-obsidian", "category": "Productivity",
            "description": "Search, read and edit notes in an Obsidian vault through the Local REST API community plugin.",
            "requirements": "uv (uvx); Obsidian with the Local REST API plugin",
            "docs": "https://github.com/MarkusPfundstein/mcp-obsidian",
            "Fields": [{"key": "api_key", "label": "Local REST API key", "type": "password", "required": True},
                       {"key": "host", "label": "Host", "type": "text", "default": "127.0.0.1"}],
            "config": lambda v: {"command": "uvx", "args": ["mcp-obsidian"],
                                 "env": {"OBSIDIAN_API_KEY": v.get("api_key") or "${OBSIDIAN_API_KEY}",
                                         "OBSIDIAN_HOST": v.get("host") or "127.0.0.1"}},
        },
        {
            "id": "notion", "name": "Notion", "vendor": "Notion", "category": "Productivity",
            "description": "Search, read and update Notion pages and databases shared with your integration.",
            "requirements": "Node.js (npx); a Notion integration token", "docs": "https://github.com/makenotion/notion-mcp-server",
            "Fields": [{"key": "token", "label": "Notion integration token", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@notionhq/notion-mcp-server"],
                                 "env": {"NOTION_TOKEN": v.get("token") or "${NOTION_TOKEN}"}},
        },
        {
            "id": "atlassian", "name": "Jira & Confluence", "vendor": "mcp-atlassian", "category": "Productivity",
            "description": "Issues, sprints and pages in Jira and Confluence (Cloud or Server).",
            "requirements": "uv (uvx); an Atlassian API token", "docs": "https://github.com/sooperset/mcp-atlassian",
            "Fields": [{"key": "site", "label": "Site URL (https://you.atlassian.net)", "type": "text", "required": True},
                       {"key": "email", "label": "Account email", "type": "text", "required": True},
                       {"key": "token", "label": "API token", "type": "password", "required": True}],
            "config": lambda v: {"command": "uvx", "args": ["mcp-atlassian"], "env": {
                "JIRA_URL": v.get("site") or "", "JIRA_USERNAME": v.get("email") or "",
                "JIRA_API_TOKEN": v.get("token") or "${JIRA_API_TOKEN}",
                "CONFLUENCE_URL": (v.get("site") or "").rstrip("/") + "/wiki" if v.get("site") else "",
                "CONFLUENCE_USERNAME": v.get("email") or "",
                "CONFLUENCE_API_TOKEN": v.get("token") or "${JIRA_API_TOKEN}"}},
        },
        {
            "id": "chrome_devtools", "name": "Chrome DevTools", "vendor": "Google Chrome", "category": "Browser & web",
            "description": "Drive Chrome with DevTools: navigation, console, network requests and performance traces.",
            "requirements": "Node.js (npx); Google Chrome", "docs": "https://github.com/ChromeDevTools/chrome-devtools-mcp",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"]},
        },
        {
            "id": "context7", "name": "Context7 docs", "vendor": "Upstash", "category": "Developer",
            "description": "Up-to-date library documentation and code examples for the model.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/upstash/context7",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@upstash/context7-mcp"]},
        },
        {
            "id": "brave_search", "name": "Brave Search", "vendor": "Brave", "category": "Browser & web",
            "description": "Web, news and image search through the Brave Search API.",
            "requirements": "Node.js (npx); a Brave Search API key", "docs": "https://github.com/brave/brave-search-mcp-server",
            "Fields": [{"key": "api_key", "label": "Brave Search API key", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@brave/brave-search-mcp-server"],
                                 "env": {"BRAVE_API_KEY": v.get("api_key") or "${BRAVE_API_KEY}"}},
        },
        {
            "id": "postgres", "name": "PostgreSQL", "vendor": "Model Context Protocol", "category": "Data",
            "description": "Read-only SQL queries and schema inspection on a PostgreSQL database.",
            "requirements": "Node.js (npx)", "docs": "https://www.npmjs.com/package/@modelcontextprotocol/server-postgres",
            "Fields": [{"key": "dsn", "label": "Connection URL", "type": "password", "required": True,
                        "help": "postgresql://user:password@localhost:5432/db"}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-postgres", "${POSTGRES_URL}"],
                                 "env": {"POSTGRES_URL": v.get("dsn") or ""}},
        },
        {
            # mcp-server-sqlite (PyPI) no longer starts with current MCP libraries; mcp-sqlite does.
            "id": "sqlite", "name": "SQLite", "vendor": "mcp-sqlite (jparkerweb)", "category": "Data",
            "description": "Query and change a local SQLite database file.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/jparkerweb/mcp-sqlite",
            "Fields": [{"key": "path", "label": "Database file", "type": "text", "default": str(Path(ws) / "data.db")}],
            "config": lambda v: {"command": "npx", "args": ["-y", "mcp-sqlite", v.get("path") or str(Path(ws) / "data.db")]},
        },
        {
            "id": "supabase", "name": "Supabase", "vendor": "Supabase", "category": "Data",
            "description": "Tables, SQL, migrations and logs of your Supabase projects. Read-only by default.",
            "requirements": "Node.js (npx); a Supabase personal access token",
            "docs": "https://github.com/supabase-community/supabase-mcp",
            "Fields": [{"key": "token", "label": "Personal access token", "type": "password", "required": True},
                       {"key": "read_only", "label": "Read-only (recommended)", "type": "checkbox", "default": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@supabase/mcp-server-supabase@latest",
                                                            *(["--read-only"] if v.get("read_only", True) else [])],
                                 "env": {"SUPABASE_ACCESS_TOKEN": v.get("token") or "${SUPABASE_ACCESS_TOKEN}"}},
        },
        {
            "id": "stripe", "name": "Stripe", "vendor": "Stripe", "category": "Business",
            "description": "Customers, payments, invoices and products in your Stripe account. Use a restricted or test key.",
            "requirements": "Node.js (npx); a Stripe secret key", "docs": "https://github.com/stripe/agent-toolkit",
            "Fields": [{"key": "api_key", "label": "Stripe secret key (sk_test_… recommended)", "type": "password",
                        "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@stripe/mcp", "--tools=all",
                                                            "--api-key=${STRIPE_SECRET_KEY}"],
                                 "env": {"STRIPE_SECRET_KEY": v.get("api_key") or ""}},
        },
        {
            "id": "gmail", "name": "Gmail", "vendor": "server-gmail-autoauth-mcp", "category": "Communication",
            "description": "Read, search, send and label your Gmail directly from this computer (no Arena in between). "
                           "First run opens a Google sign-in with your own OAuth client file.",
            "requirements": "Node.js (npx); a Google Cloud OAuth client (gcp-oauth.keys.json)",
            "docs": "https://github.com/GongRzhe/Gmail-MCP-Server",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@gongrzhe/server-gmail-autoauth-mcp"]},
        },
        {
            "id": "slack", "name": "Slack", "vendor": "Model Context Protocol", "category": "Communication",
            "description": "Channels, messages, threads and reactions in your Slack workspace.",
            "requirements": "Node.js (npx); a Slack bot token", "docs": "https://www.npmjs.com/package/@modelcontextprotocol/server-slack",
            "Fields": [{"key": "token", "label": "Bot token (xoxb-…)", "type": "password", "required": True},
                       {"key": "team", "label": "Team ID (T…)", "type": "text", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-slack"],
                                 "env": {"SLACK_BOT_TOKEN": v.get("token") or "${SLACK_BOT_TOKEN}", "SLACK_TEAM_ID": v.get("team") or ""}},
        },
        {
            "id": "discord", "name": "Discord", "vendor": "mcp-discord", "category": "Communication",
            "description": "Read and send messages in servers your Discord bot is in.",
            "requirements": "Node.js (npx); a Discord bot token", "docs": "https://github.com/barryyip0625/mcp-discord",
            "Fields": [{"key": "token", "label": "Bot token", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "mcp-discord"],
                                 "env": {"DISCORD_TOKEN": v.get("token") or "${DISCORD_TOKEN}"}},
        },
        {
            "id": "gdrive", "name": "Google Drive", "vendor": "Model Context Protocol", "category": "Productivity",
            "description": "Search and read files in your Google Drive (Docs, Sheets and Slides are exported as text).",
            "requirements": "Node.js (npx); a Google Cloud OAuth client", "docs": "https://www.npmjs.com/package/@modelcontextprotocol/server-gdrive",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-gdrive"]},
        },
        {
            "id": "tripo", "name": "Tripo 3D", "vendor": "Tripo AI", "category": "Design & 3D", "logo": "tripo3d.ai",
            "description": "Generate 3D models from a prompt with Tripo and import them straight into Blender.",
            "requirements": "uv (uvx); Blender with the Tripo AI add-on and the BlenderMCP add-on running",
            "docs": "https://pypi.org/project/tripo-mcp/",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["tripo-mcp"]},
        },
        {
            "id": "gcal", "name": "Google Calendar", "vendor": "google-calendar-mcp (nspady)", "category": "Productivity",
            "description": "List, create, update and search events across your calendars, and find free time.",
            "requirements": "Node.js (npx); a Google Cloud OAuth client file (Desktop app)",
            "docs": "https://github.com/nspady/google-calendar-mcp",
            "Fields": [{"key": "credentials", "label": "Path to your OAuth client JSON (gcp-oauth.keys.json)", "type": "text", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@cocal/google-calendar-mcp"],
                                 "env": {"GOOGLE_OAUTH_CREDENTIALS": v.get("credentials") or ""}},
        },
        {
            "id": "magic21st", "name": "21st.dev Magic", "vendor": "21st.dev", "category": "Design & 3D",
            "description": "Generate polished UI components from a prompt and browse 21st.dev's component library.",
            "requirements": "Node.js (npx); a 21st.dev API key", "docs": "https://github.com/21st-dev/magic-mcp",
            "Fields": [{"key": "api_key", "label": "21st.dev API key", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@21st-dev/magic@latest", "API_KEY=${API_KEY}"],
                                 "env": {"API_KEY": v.get("api_key") or "${API_KEY}"}},
        },
        {
            "id": "todoist", "name": "Todoist", "vendor": "todoist-mcp-server", "category": "Productivity",
            "description": "Create, find, update and complete Todoist tasks in plain language.",
            "requirements": "Node.js (npx); a Todoist API token", "docs": "https://github.com/abhiz123/todoist-mcp-server",
            "Fields": [{"key": "token", "label": "Todoist API token", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@abhiz123/todoist-mcp-server"],
                                 "env": {"TODOIST_API_TOKEN": v.get("token") or "${TODOIST_API_TOKEN}"}},
        },
        {
            "id": "sentry", "name": "Sentry", "vendor": "Sentry", "category": "Developer",
            "description": "Issues, errors and stack traces from your Sentry projects.",
            "requirements": "Node.js (npx); a Sentry auth token", "docs": "https://github.com/getsentry/sentry-mcp",
            "Fields": [{"key": "token", "label": "Sentry auth token", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@sentry/mcp-server"],
                                 "env": {"SENTRY_ACCESS_TOKEN": v.get("token") or "${SENTRY_ACCESS_TOKEN}"}},
        },
        {
            "id": "desktop_commander", "name": "Desktop Commander", "vendor": "wonderwhy-er", "category": "Developer",
            "description": "Terminal commands, long-running processes, file search and surgical code edits anywhere on this PC.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/wonderwhy-er/DesktopCommanderMCP",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@wonderwhy-er/desktop-commander"]},
        },
        {
            "id": "vscode", "name": "Visual Studio Code", "vendor": "vscode-mcp-server (juehang)", "category": "Developer",
            "description": "Let the model read, edit and run code inside your open VS Code workspace, with VS Code's own diagnostics.",
            "requirements": "VS Code with the \"VS Code MCP Server\" extension (juehang.vscode-mcp-server) turned on",
            "docs": "https://github.com/juehang/vscode-mcp-server",
            "Fields": [_url_field("http://localhost:3000/mcp", "Extension server URL")],
            "config": lambda v: _http(v.get("url") or "http://localhost:3000/mcp"),
        },
        {
            "id": "browsermcp", "name": "Browser MCP", "vendor": "browsermcp.io", "category": "Browser & web",
            "description": "Drive your own Chrome or Brave (signed in, real profile) through the Browser MCP extension.",
            "requirements": "Node.js (npx); the Browser MCP extension in Chrome or Brave",
            "docs": "https://docs.browsermcp.io/setup-server",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@browsermcp/mcp@latest"]},
        },
        {
            "id": "firecrawl", "name": "Firecrawl", "vendor": "Firecrawl", "category": "Browser & web",
            "description": "Scrape, crawl and search the web into clean Markdown, including JavaScript-heavy pages.",
            "requirements": "Node.js (npx); a Firecrawl API key", "docs": "https://github.com/firecrawl/firecrawl-mcp-server",
            "Fields": [{"key": "api_key", "label": "Firecrawl API key", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "firecrawl-mcp"],
                                 "env": {"FIRECRAWL_API_KEY": v.get("api_key") or "${FIRECRAWL_API_KEY}"}},
        },
        {
            "id": "youtube_transcript", "name": "YouTube transcripts", "vendor": "kimtaeyoon83", "category": "Browser & web",
            "description": "Fetch the transcript of any YouTube video so the model can summarize or quote it.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/kimtaeyoon83/mcp-server-youtube-transcript",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@kimtaeyoon83/mcp-server-youtube-transcript"]},
        },
        {
            "id": "mobile", "name": "Android & iOS devices", "vendor": "mobile-next", "category": "System",
            "description": "Tap, type, swipe and read the screen of an Android phone or emulator (ADB) or an iOS simulator.",
            "requirements": "Node.js (npx); Android platform-tools (adb) for Android", "docs": "https://github.com/mobile-next/mobile-mcp",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@mobilenext/mobile-mcp@latest"]},
        },
        {
            "id": "obs", "name": "OBS Studio", "vendor": "obs-mcp (royshil)", "category": "Design & 3D",
            "description": "Switch scenes, toggle sources and start or stop streaming and recording in OBS.",
            "requirements": "Node.js (npx); OBS 28+ with WebSocket server on (Tools > WebSocket Server Settings)",
            "docs": "https://github.com/royshil/obs-mcp",
            "Fields": [{"key": "password", "label": "OBS WebSocket password", "type": "password"}],
            "config": lambda v: {"command": "npx", "args": ["-y", "obs-mcp@latest"],
                                 "env": {"OBS_WEBSOCKET_PASSWORD": v.get("password") or ""}},
        },
        {
            "id": "minecraft", "name": "Minecraft (Java)", "vendor": "yuniko-software", "category": "Games",
            "description": "A bot that joins your world and builds, mines, moves and chats on command. Open the world to LAN first.",
            "requirements": "Node.js (npx); Minecraft Java Edition with the world opened to LAN",
            "docs": "https://github.com/yuniko-software/minecraft-mcp-server",
            "Fields": [{"key": "port", "label": "LAN port shown in Minecraft", "type": "text", "default": "25565"},
                       {"key": "username", "label": "Bot name", "type": "text", "default": "ArenaBot"}],
            "config": lambda v: {"command": "npx", "args": ["-y", "minecraft-mcp-server", "--host", "localhost",
                                                            "--port", str(v.get("port") or "25565"),
                                                            "--username", str(v.get("username") or "ArenaBot")]},
        },
        {
            "id": "telegram", "name": "Telegram", "vendor": "chaindead", "category": "Communication",
            "description": "Read your chats, search messages and draft replies with your own Telegram account.",
            "requirements": "Node.js (npx); an API ID and hash from my.telegram.org; run its one-time login first",
            "docs": "https://github.com/chaindead/telegram-mcp",
            "Fields": [{"key": "app_id", "label": "API ID", "type": "text", "required": True},
                       {"key": "api_hash", "label": "API hash", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@chaindead/telegram-mcp"],
                                 "env": {"TG_APP_ID": v.get("app_id") or "", "TG_API_HASH": v.get("api_hash") or ""}},
        },
        {
            "id": "n8n", "name": "n8n", "vendor": "n8n-mcp (czlonkowski)", "category": "Productivity",
            "description": "Build and fix n8n workflows with docs for 500+ nodes; manage your instance with an API key.",
            "requirements": "Node.js (npx); optional n8n URL and API key", "docs": "https://github.com/czlonkowski/n8n-mcp",
            "Fields": [{"key": "url", "label": "n8n URL (optional)", "type": "text", "default": ""},
                       {"key": "api_key", "label": "n8n API key (optional)", "type": "password"}],
            "config": lambda v: {"command": "npx", "args": ["-y", "n8n-mcp"],
                                 "env": {"MCP_MODE": "stdio", "LOG_LEVEL": "error", "DISABLE_CONSOLE_OUTPUT": "true",
                                         **({"N8N_API_URL": v["url"], "N8N_API_KEY": v.get("api_key") or ""} if v.get("url") else {})}},
        },
        {
            "id": "airtable", "name": "Airtable", "vendor": "airtable-mcp-server", "category": "Data",
            "description": "List bases and tables, search, create and update records.",
            "requirements": "Node.js (npx); an Airtable personal access token", "docs": "https://github.com/domdomegg/airtable-mcp-server",
            "Fields": [{"key": "token", "label": "Personal access token", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "airtable-mcp-server"],
                                 "env": {"AIRTABLE_API_KEY": v.get("token") or "${AIRTABLE_API_KEY}"}},
        },
        {
            "id": "elevenlabs", "name": "ElevenLabs", "vendor": "ElevenLabs", "category": "Design & 3D",
            "description": "Text to speech, voice cloning, sound effects and transcription.",
            "requirements": "uv (uvx); an ElevenLabs API key", "docs": "https://github.com/elevenlabs/elevenlabs-mcp",
            "Fields": [{"key": "api_key", "label": "ElevenLabs API key", "type": "password", "required": True}],
            "config": lambda v: {"command": "uvx", "args": ["elevenlabs-mcp"],
                                 "env": {"ELEVENLABS_API_KEY": v.get("api_key") or "${ELEVENLABS_API_KEY}"}},
        },
        {
            "id": "aws_docs", "name": "AWS Documentation", "vendor": "AWS Labs", "category": "Developer",
            "description": "Search and read the official AWS documentation.",
            "requirements": "uv (uvx)", "docs": "https://awslabs.github.io/mcp/servers/aws-documentation-mcp-server",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["awslabs.aws-documentation-mcp-server@latest"],
                                               "env": {"FASTMCP_LOG_LEVEL": "ERROR"}},
        },
        {
            "id": "docker_mcp", "name": "Docker containers", "vendor": "mcp-server-docker", "category": "System",
            "description": "List, start, stop and inspect containers, images, volumes and networks.",
            "requirements": "uv (uvx); Docker Desktop running", "docs": "https://github.com/ckreiling/mcp-server-docker",
            "Fields": [], "config": lambda v: {"command": "uvx", "args": ["mcp-server-docker"]},
        },
        {
            "id": "kubernetes", "name": "Kubernetes", "vendor": "Flux159", "category": "System",
            "description": "Pods, deployments, logs and Helm charts in your current kubectl context.",
            "requirements": "Node.js (npx); kubectl with a configured context", "docs": "https://github.com/Flux159/mcp-server-kubernetes",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "mcp-server-kubernetes"]},
        },
        {
            "id": "mongodb", "name": "MongoDB", "vendor": "MongoDB", "category": "Data",
            "description": "Query collections and inspect schemas in a MongoDB database (read-only by default).",
            "requirements": "Node.js (npx)", "docs": "https://github.com/mongodb-js/mongodb-mcp-server",
            "Fields": [{"key": "dsn", "label": "Connection string", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "mongodb-mcp-server", "--readOnly"],
                                 "env": {"MDB_MCP_CONNECTION_STRING": v.get("dsn") or ""}},
        },
        {
            "id": "shopify_dev", "name": "Shopify (developer)", "vendor": "Shopify", "category": "Business",
            "description": "Shopify API docs and GraphQL schema for building apps and themes.",
            "requirements": "Node.js (npx)", "docs": "https://github.com/Shopify/dev-mcp",
            "Fields": [], "config": lambda v: {"command": "npx", "args": ["-y", "@shopify/dev-mcp@latest"]},
        },
        {
            "id": "google_maps", "name": "Google Maps", "vendor": "Model Context Protocol", "category": "Browser & web",
            "description": "Places search, directions, distances and geocoding.",
            "requirements": "Node.js (npx); a Google Maps API key", "docs": "https://www.npmjs.com/package/@modelcontextprotocol/server-google-maps",
            "Fields": [{"key": "api_key", "label": "Google Maps API key", "type": "password", "required": True}],
            "config": lambda v: {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-google-maps"],
                                 "env": {"GOOGLE_MAPS_API_KEY": v.get("api_key") or "${GOOGLE_MAPS_API_KEY}"}},
        },
        {
            "id": "home_assistant", "name": "Home Assistant", "vendor": "Home Assistant", "category": "System",
            "description": "Lights, sensors and automations through Home Assistant's built-in MCP Server integration.",
            "requirements": "Home Assistant 2025.2+ with the MCP Server integration; a long-lived access token",
            "docs": "https://www.home-assistant.io/integrations/mcp_server/",
            "Fields": [_url_field("http://homeassistant.local:8123/api/mcp"),
                       {"key": "token", "label": "Long-lived access token", "type": "password", "required": True}],
            "config": lambda v: _http(v.get("url") or "http://homeassistant.local:8123/api/mcp", v.get("token") or ""),
        },
    ]


# Hosted MCP servers: the services Claude lists as connectors, usable by the
# Local Agent and your own-key models.  URLs come from the MCP registry and were
# probed (Nov 2026) for how they sign in:
#   open   - no sign-in: the app talks to the URL directly, nothing to install.
#   oauth  - browser sign-in.  `mcp-remote` (github.com/geelen/mcp-remote) registers
#            itself with the service, opens your browser and keeps the token in
#            ~/.mcp-auth.
#   client - browser sign-in, but the service only accepts apps it knows, so you
#            paste the client ID of your own OAuth app (redirect URI
#            http://localhost:3334/oauth/callback).
#   key    - an API key sent as a Bearer header.
OAUTH_CALLBACK = "http://localhost:3334/oauth/callback"
_SAFE_URL_RE = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/:@!$&'()*+,;=?#-]*)?$")

_R = [
    # id, name, category, url, auth, logo domain, description
    ("higgsfield", "Higgsfield", "Design & 3D", "https://mcp.higgsfield.ai/mcp", "oauth", "higgsfield.ai",
     "Generate images and cinematic video clips with Higgsfield's models."),
    ("canva", "Canva", "Design & 3D", "https://mcp.canva.com/mcp", "oauth", "canva.com",
     "Search, create, autofill and export Canva designs."),
    ("figma_remote", "Figma", "Design & 3D", "https://mcp.figma.com/mcp", "oauth", "figma.com",
     "Design context, variables and screenshots from Figma files, without the desktop app."),
    ("webflow", "Webflow", "Design & 3D", "https://mcp.webflow.com/mcp", "oauth", "webflow.com",
     "Sites, pages and CMS collections in Webflow."),
    ("wix", "Wix", "Business", "https://mcp.wix.com/mcp", "oauth", "wix.com",
     "Build and manage Wix sites, stores and bookings."),
    ("squarespace", "Squarespace", "Business", "https://mcp.squarespace.com/mcp", "open", "squarespace.com",
     "Find domains and run your Squarespace store's orders, products and customers."),
    ("shopify", "Shopify", "Business", "https://setup.shopify.com/mcp", "open", "shopify.com",
     "Start a store, check domains and build store previews; sign in to manage your store."),
    ("gmail_remote", "Gmail", "Communication", "https://gmailmcp.googleapis.com/mcp/v1", "open", "mail.google.com",
     "Google's hosted Gmail server. Google limits which apps may sign in; if it refuses, use the local Gmail template."),
    ("gcal_remote", "Google Calendar", "Productivity", "https://calendarmcp.googleapis.com/mcp/v1", "open", "calendar.google.com",
     "Google's hosted Calendar server. If Google refuses the sign-in, use the local Google Calendar template."),
    ("gdrive_remote", "Google Drive", "Productivity", "https://drivemcp.googleapis.com/mcp/v1", "open", "drive.google.com",
     "Google's hosted Drive server. If Google refuses the sign-in, use the local Google Drive template."),
    ("slack_remote", "Slack", "Communication", "https://mcp.slack.com/mcp", "client", "slack.com",
     "Search, read and send Slack messages and canvases. Needs your own Slack app's client ID."),
    ("intercom", "Intercom", "Communication", "https://mcp.intercom.com/mcp", "oauth", "intercom.com",
     "Search conversations, contacts and help-center articles."),
    ("fireflies", "Fireflies", "Communication", "https://api.fireflies.ai/mcp", "oauth", "fireflies.ai",
     "Meeting transcripts, summaries and action items."),
    ("zoom", "Zoom Canvas", "Communication", "https://mcp.zoom.us/mcp/canvas/streamable", "client", "zoom.us",
     "Create and share Zoom Docs canvases. Needs your own Zoom app's client ID."),
    ("notion_remote", "Notion", "Productivity", "https://mcp.notion.com/mcp", "oauth", "notion.so",
     "Search, read and edit Notion pages and databases. Sign in, no token to paste."),
    ("linear", "Linear", "Productivity", "https://mcp.linear.app/mcp", "oauth", "linear.app",
     "Find, create and update issues, projects and cycles."),
    ("asana", "Asana", "Productivity", "https://mcp.asana.com/v2/mcp", "client", "asana.com",
     "Tasks, projects and goals in Asana. Needs your own Asana app's client ID."),
    ("atlassian_remote", "Atlassian", "Productivity", "https://mcp.atlassian.com/v2/mcp", "oauth", "atlassian.com",
     "Jira, Confluence, Bitbucket and Loom through Atlassian's hosted Rovo server."),
    ("trello", "Trello", "Productivity", "https://mcp.trello.com/v1", "oauth", "trello.com",
     "Boards, lists, cards and checklists in Trello."),
    ("monday", "monday.com", "Productivity", "https://mcp.monday.com/mcp", "oauth", "monday.com",
     "Boards, items, workflows and dashboards in monday.com."),
    ("clickup", "ClickUp", "Productivity", "https://mcp.clickup.com/mcp", "oauth", "clickup.com",
     "Tasks, lists, docs and comments in ClickUp."),
    ("guru", "Guru", "Productivity", "https://mcp.api.getguru.com/mcp", "oauth", "getguru.com",
     "Search and update your company knowledge cards."),
    ("zapier", "Zapier", "Productivity", "https://mcp.zapier.com/api/v1/connect", "oauth", "zapier.com",
     "Run actions in 9,000+ apps and build automations."),
    ("hubspot", "HubSpot", "Sales & CRM", "https://mcp.hubspot.com/anthropic", "client", "hubspot.com",
     "Search and update CRM contacts, companies and deals. Needs your own HubSpot app's client ID."),
    ("apollo", "Apollo.io", "Sales & CRM", "https://mcp.apollo.io/mcp", "oauth", "apollo.io",
     "Find and enrich leads, manage contacts and sequences."),
    ("clay", "Clay", "Sales & CRM", "https://api.clay.com/v3/mcp", "oauth", "clay.com",
     "Research accounts and prospects and personalize outreach."),
    ("similarweb", "Similarweb", "Sales & CRM", "https://mcp.similarweb.com/", "oauth", "similarweb.com",
     "Web traffic, rankings and audience data for any site or app."),
    ("tiktok_ads", "TikTok for Business", "Marketing", "https://business-api.tiktok.com/open_mcp/tt-ads-mcp-layer-anthropic", "oauth", "tiktok.com",
     "Create, manage and analyze TikTok ad campaigns."),
    ("mailchimp", "Mailchimp", "Marketing", "https://ai-inc.mailchimp.com/claude/mcp/v2", "oauth", "mailchimp.com",
     "Plan, write and save email campaigns."),
    ("metricool", "Metricool", "Marketing", "https://ai.metricool.com/mcp", "oauth", "metricool.com",
     "Schedule social posts and read your social analytics."),
    ("amplitude", "Amplitude", "Data", "https://mcp.amplitude.com/mcp", "oauth", "amplitude.com",
     "Charts, dashboards, experiments and user metrics."),
    ("airwallex", "Airwallex", "Finance", "https://mcp.airwallex.com/mcp", "oauth", "airwallex.com",
     "Balances, transfers, cards and billing in Airwallex."),
    ("paypal", "PayPal", "Finance", "https://mcp.paypal.com/mcp", "oauth", "paypal.com",
     "Invoices, orders, products and disputes."),
    ("square", "Square", "Finance", "https://mcp.squareup.com/mcp", "oauth", "squareup.com",
     "Payments, catalog, customers and orders in Square."),
    ("stripe_remote", "Stripe", "Finance", "https://mcp.stripe.com/", "key", "stripe.com",
     "Customers, payments, invoices and Stripe docs. Use a restricted API key (rk_…)."),
    ("expensify", "Expensify", "Finance", "https://www.expensify.com/mcp", "oauth", "expensify.com",
     "Search and analyze expenses and reports."),
    ("ramp", "Ramp", "Finance", "https://ramp-mcp-remote.ramp.com/mcp", "oauth", "ramp.com",
     "Spend, expenses, bills and approvals in Ramp."),
    ("gusto", "Gusto", "Finance", "https://mcp.api.gusto.com/anthropic", "oauth", "gusto.com",
     "Payroll, people and benefits data in Gusto."),
    ("xero", "Xero", "Finance", "https://mcp.xero.com/mcp", "client", "xero.com",
     "Profit and loss, cash, invoices and contacts. Needs your own Xero app's client ID."),
    ("myob", "MYOB", "Finance", "https://mcp.myob.com/mcp", "client", "myob.com",
     "Business finances in MYOB. Needs your own MYOB app's client ID."),
    ("docusign", "Docusign", "Business", "https://mcp.docusign.com/mcp", "client", "docusign.com",
     "Agreements, envelopes and templates. Needs your own Docusign app's client ID."),
    ("vercel", "Vercel", "Developer", "https://mcp.vercel.com/", "oauth", "vercel.com",
     "Projects, deployments and build logs on Vercel."),
    ("cloudflare", "Cloudflare", "Developer", "https://bindings.mcp.cloudflare.com/mcp", "oauth", "cloudflare.com",
     "Workers, KV, R2, D1 and other Cloudflare developer-platform resources."),
    ("cloudflare_docs", "Cloudflare Docs", "Developer", "https://docs.mcp.cloudflare.com/mcp", "open", "cloudflare.com",
     "Search Cloudflare's documentation."),
    ("sentry_remote", "Sentry", "Developer", "https://mcp.sentry.dev/mcp", "oauth", "sentry.io",
     "Issues, stack traces and releases from Sentry."),
    ("githits", "GitHits", "Developer", "https://mcp.githits.com/", "oauth", "githits.com",
     "Version-aware code examples, changelogs and dependency info for open-source packages."),
    ("huggingface", "Hugging Face", "Developer", "https://huggingface.co/mcp", "open", "huggingface.co",
     "Search models, datasets, papers and Spaces."),
    ("deepwiki", "DeepWiki", "Developer", "https://mcp.deepwiki.com/mcp", "open", "deepwiki.com",
     "Ask questions about any public GitHub repository."),
    ("context7_remote", "Context7", "Developer", "https://mcp.context7.com/mcp", "open", "context7.com",
     "Up-to-date library docs and code examples for your prompts."),
    ("supabase_remote", "Supabase", "Data", "https://mcp.supabase.com/mcp", "oauth", "supabase.com",
     "Tables, SQL, migrations and logs of your Supabase projects."),
    ("neon", "Neon", "Data", "https://mcp.neon.tech/mcp", "oauth", "neon.tech",
     "Serverless Postgres: projects, branches and SQL."),
    ("exa", "Exa Search", "Browser & web", "https://mcp.exa.ai/mcp", "open", "exa.ai",
     "Web and code search built for AI agents."),
]

AUTH_LABELS = {"open": "No sign-in", "oauth": "Sign in", "client": "Sign in (own app)", "key": "API key"}


def _remote_config(url: str, client_file: str = "") -> Dict[str, Any]:
    args = ["-y", "mcp-remote", url]
    if client_file:
        args += ["--static-oauth-client-info", f"@{client_file}"]
    return {"command": "npx", "args": args}


def _client_info_file(preset_id: str, values: Dict[str, Any]) -> str:
    """mcp-remote reads a pre-registered client from a file, so the secret never
    appears on a command line."""
    client_id = str(values.get("client_id") or "").strip()
    if not re.match(r"^[A-Za-z0-9._:-]{4,200}$", client_id):
        raise ValueError("Enter the client ID of your OAuth app (letters, digits, . _ : -).")
    info = {"client_id": client_id, "redirect_uris": [OAUTH_CALLBACK]}
    secret = str(values.get("client_secret") or "").strip()
    if secret:
        info["client_secret"] = secret
    folder = CONFIG_DIR / "mcp-oauth"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{preset_id}.json"
    path.write_text(json.dumps(info), encoding="utf-8")
    return str(path)


def _remote_preset(pid: str, name: str, category: str, url: str, auth: str, domain: str, desc: str) -> Dict[str, Any]:
    fields: List[Dict[str, Any]] = [_url_field(url)]
    if auth == "key":
        fields.append({"key": "token", "label": "API key", "type": "password", "required": True})
        config = lambda v, u=url: _http(v.get("url") or u, v.get("token") or "")
        requirements = "An API key from the service"
    elif auth == "open":
        config = lambda v, u=url: {"url": v.get("url") or u}
        requirements = "Nothing to install"
    else:
        if auth == "client":
            fields += [{"key": "client_id", "label": "OAuth client ID", "type": "text", "required": True,
                        "help": f"Create an app in the service's developer console with redirect URI {OAUTH_CALLBACK}."},
                       {"key": "client_secret", "label": "Client secret (if the app has one)", "type": "password"}]
        config = lambda v, u=url, a=auth, p=pid: _remote_config(
            v.get("url") or u, _client_info_file(p, v) if a == "client" else "")
        requirements = "Node.js (npx); your account on the service"
    return {"id": pid, "name": name, "vendor": domain, "category": category, "kind": "remote", "auth": auth,
            "logo": domain, "description": desc, "docs": f"https://{domain}", "requirements": requirements,
            "Fields": fields, "config": config}


def remote_presets() -> List[Dict[str, Any]]:
    presets = [_remote_preset(*row) for row in _R]
    presets.append({
        "id": "remote_custom", "name": "Any hosted MCP", "vendor": "mcp-remote", "category": "Developer",
        "kind": "remote", "auth": "oauth", "docs": "https://github.com/geelen/mcp-remote",
        "description": "Paste the MCP URL of any hosted service. Your browser opens to sign in on first connect.",
        "requirements": "Node.js (npx)",
        "Fields": [_url_field("", "MCP URL (https://…/mcp or …/sse)") | {"required": True},
                   {"key": "name", "label": "Name", "type": "text", "default": "", "help": "Optional; shown in the list."}],
        "config": lambda v: _remote_config(v.get("url") or ""),
    })
    return presets


# What a preset needs installed, keyed by the command it runs.
RUNTIMES: Dict[str, Dict[str, Any]] = {
    "node": {"label": "Node.js", "exes": ["npx"], "winget": "OpenJS.NodeJS.LTS", "url": "https://nodejs.org/en/download"},
    "uv": {"label": "uv", "exes": ["uvx"], "winget": "astral-sh.uv", "url": "https://docs.astral.sh/uv/getting-started/installation/"},
    "docker": {"label": "Docker", "exes": ["docker"], "winget": "Docker.DockerDesktop", "url": "https://docs.docker.com/get-started/get-docker/"},
}
_COMMAND_RUNTIME = {"npx": "node", "node": "node", "npm": "node", "uvx": "uv", "uv": "uv", "docker": "docker"}


# Where installers put these tools when the app's PATH does not know yet (a
# fresh install, or winget could not create its command alias).
_RUNTIME_DIRS = {
    "npx": ["%ProgramFiles%/nodejs", "%APPDATA%/npm"],
    "uvx": ["%LOCALAPPDATA%/Microsoft/WinGet/Packages/astral-sh.uv_*", "~/.local/bin", "~/.cargo/bin",
            "%ProgramData%/chocolatey/bin"],
    "docker": ["%ProgramFiles%/Docker/Docker/resources/bin"],
}


def find_runtime(exe: str) -> str:
    """shutil.which, then the usual install folders; a hit outside PATH is added
    to this process's PATH so the MCP servers it starts find the tool too."""
    hit = shutil.which(exe)
    if hit:
        return hit
    for pattern in _RUNTIME_DIRS.get(exe, []):
        # %VAR% is expanded here, not with os.path.expandvars, which only knows %VAR% on Windows.
        pattern = os.path.expanduser(re.sub(r"%([A-Za-z0-9_()]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), pattern))
        for folder in sorted(Path(pattern).parent.glob(Path(pattern).name)) if "*" in pattern else [Path(pattern)]:
            for name in (f"{exe}.exe", f"{exe}.cmd", exe):
                candidate = folder / name
                if candidate.is_file():
                    os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"
                    return str(candidate)
    return ""


def runtime_status() -> Dict[str, Dict[str, Any]]:
    from arena import components
    out = {}
    for key, info in RUNTIMES.items():
        found = next((hit for hit in (find_runtime(exe) for exe in info["exes"]) if hit), "")
        methods = components.install_methods(key)
        out[key] = {"label": info["label"], "found": found or "", "url": info["url"], "methods": methods,
                    "installable": any(m in ("winget", "choco") for m in methods)}
    return out


def preset_needs(preset: Dict[str, Any]) -> List[str]:
    """Runtimes the preset's command needs ([] for a plain HTTP/SSE server)."""
    if preset.get("auth") in ("oauth", "client"):
        return ["node"]
    defaults = {f.get("key"): f.get("default", "") for f in preset.get("Fields", []) if isinstance(f, dict)}
    try:
        entry = preset["config"](defaults)
    except Exception:
        return []
    command = Path(str(entry.get("command") or "")).stem.lower()
    runtime = _COMMAND_RUNTIME.get(command)
    return [runtime] if runtime else []


def install_runtime(key: str, method: Optional[str] = None) -> Dict[str, Any]:
    """Install Node.js, uv or Docker through Settings > Components' installer:
    winget, then Chocolatey, else {"choose": [...]} so the user picks how."""
    if key not in RUNTIMES:
        raise ValueError(f"Unknown runtime: {key}")
    from arena import components
    result = components.start_install(key, method)
    if not result.get("ok"):
        raise ValueError(result.get("error") or f"Could not install {RUNTIMES[key]['label']}")
    return dict(result, runtime=key, label=RUNTIMES[key]["label"])


PRESET_LOGOS = {
    "filesystem": "modelcontextprotocol.io", "git": "git-scm.com", "fetch": "modelcontextprotocol.io",
    "memory": "modelcontextprotocol.io", "time": "modelcontextprotocol.io", "sequential_thinking": "modelcontextprotocol.io",
    "everything": "modelcontextprotocol.io", "github": "github.com", "playwright": "playwright.dev",
    "blender": "blender.org", "godot": "godotengine.org", "unity": "unity.com", "freecad": "freecad.org",
    "ableton": "ableton.com", "figma": "figma.com", "x64dbg": "x64dbg.com", "ghidra": "ghidra-sre.org",
    "ida": "hex-rays.com", "windows": "microsoft.com", "excel": "microsoft.com", "obsidian": "obsidian.md",
    "notion": "notion.so", "atlassian": "atlassian.com", "chrome_devtools": "developer.chrome.com",
    "context7": "context7.com", "brave_search": "brave.com", "postgres": "postgresql.org", "sqlite": "sqlite.org",
    "supabase": "supabase.com", "stripe": "stripe.com", "gmail": "mail.google.com", "slack": "slack.com",
    "discord": "discord.com", "gdrive": "drive.google.com", "gcal": "calendar.google.com", "todoist": "todoist.com",
    "sentry": "sentry.io", "mongodb": "mongodb.com", "shopify_dev": "shopify.dev", "google_maps": "maps.google.com",
    "home_assistant": "home-assistant.io", "magic21st": "21st.dev", "tripo": "tripo3d.ai",
    "desktop_commander": "desktopcommander.app", "vscode": "code.visualstudio.com", "browsermcp": "browsermcp.io",
    "firecrawl": "firecrawl.dev", "youtube_transcript": "youtube.com", "mobile": "android.com", "obs": "obsproject.com",
    "minecraft": "minecraft.net", "telegram": "telegram.org", "n8n": "n8n.io", "airtable": "airtable.com",
    "elevenlabs": "elevenlabs.io", "aws_docs": "aws.amazon.com", "docker_mcp": "docker.com", "kubernetes": "kubernetes.io",
}


def preset_display(preset_id: Optional[str]) -> Tuple[str, str]:
    """(name, logo url) of the template a server was added from."""
    if not preset_id:
        return "", ""
    for row in _R:
        if row[0] == preset_id:
            return row[1], preset_logo_url({"id": row[0], "logo": row[5]})
    for preset in software_presets("."):
        if preset["id"] == preset_id:
            return preset["name"], preset_logo_url(preset)
    names = {"filesystem": "Filesystem", "git": "Git", "fetch": "Fetch", "memory": "Memory", "time": "Time",
             "sequential_thinking": "Sequential Thinking", "everything": "Everything", "github": "GitHub",
             "playwright": "Playwright"}
    return names.get(preset_id, ""), preset_logo_url({"id": preset_id})


def preset_logo_url(preset: Dict[str, Any]) -> str:
    domain = preset.get("logo") or PRESET_LOGOS.get(preset["id"], "")
    return f"https://www.google.com/s2/favicons?domain={domain}&sz=64" if domain else ""


def _public_preset(preset: Dict[str, Any], installed: bool,
                   runtimes: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    needs = preset_needs(preset)
    runtimes = runtimes if runtimes is not None else runtime_status()
    return {
        "id": preset["id"], "name": preset["name"], "vendor": preset.get("vendor", ""),
        "description": preset.get("description", ""), "requirements": preset.get("requirements", ""),
        "docs": preset.get("docs", ""), "Fields": preset.get("Fields", []), "installed": bool(installed),
        "category": preset.get("category", "Developer"),
        "kind": preset.get("kind", "url" if not needs else "local"),
        "auth": preset.get("auth", ""), "logo_url": preset_logo_url(preset),
        "needs": needs, "missing": [r for r in needs if not runtimes.get(r, {}).get("found")],
        "detectable": preset["id"] in APP_LOCATIONS,
        "found": detect_app(preset["id"]) if preset["id"] in APP_LOCATIONS else "",
    }


def build_preset_entry(preset_id: str, workspace: Path, values: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Any]]:
    values = values or {}
    for preset in official_presets(workspace):
        if preset["id"] == preset_id:
            name = preset_id
            if preset.get("kind") == "remote":
                default = next((f.get("default", "") for f in preset.get("Fields", []) if f.get("key") == "url"), "")
                url = str(values.get("url") or default or "").strip()
                if not _SAFE_URL_RE.match(url):
                    raise ValueError("Enter the MCP URL, starting with https:// (no spaces, quotes or %).")
                if preset_id == "remote_custom":
                    host = re.sub(r"^https?://(www\.|mcp\.)?", "", url).split("/")[0].split(".")[0]
                    name = validate_server_name(_sanitize_alias_part(values.get("name") or host))
            entry = dict(preset["config"](values))
            entry.update({
                "description": preset.get("description", ""),
                "x-arena-preset": preset_id,
            })
            return name, entry
    raise ValueError(f"Unknown official connector: {preset_id}")


class ConnectorManager:
    def __init__(self, workspace_provider: Callable[[], Path], config_path: Optional[Path] = None):
        self._workspace_provider = workspace_provider
        self._config_path = _config_path(config_path)
        self._clients: Dict[str, McpStdioClient] = {}
        self._signatures: Dict[str, str] = {}
        self._errors: Dict[str, str] = {}
        self._lock = threading.RLock()

    @property
    def config_path(self) -> Path:
        return self._config_path

    def _servers(self) -> Dict[str, Dict[str, Any]]:
        return configured_servers(self._config_path)

    @staticmethod
    def _signature(server: Dict[str, Any]) -> str:
        raw = server.get("raw") or {}
        return json.dumps(raw, ensure_ascii=False, sort_keys=True, default=str)

    def _drop_stale(self, servers: Dict[str, Dict[str, Any]]) -> None:
        for name in list(self._clients):
            server = servers.get(name)
            if server is None or not server.get("enabled") \
                    or self._signatures.get(name) != self._signature(server):
                self.disconnect(name)

    def list(self) -> Dict[str, Any]:
        ensure_config_dir()
        try:
            servers = self._servers()
            config_error = None
        except ValueError as e:
            servers, config_error = {}, str(e)
        with self._lock:
            if not config_error:
                self._drop_stale(servers)
            summaries = [self._summary(server) for server in servers.values()]
        workspace = self._workspace_provider()
        installed_ids = {s.get("preset_id") for s in servers.values()}
        runtimes = runtime_status()
        return {
            "ok": config_error is None,
            "config_path": str(self._config_path),
            "config_error": config_error,
            "servers": summaries,
            "presets": [_public_preset(p, p["id"] in servers or (p["id"] in installed_ids and p["id"] != "remote_custom"), runtimes)
                        for p in official_presets(workspace)],
            "runtimes": runtimes,
            "transports": {"stdio": True, "http": True, "sse": True},
        }

    def _summary(self, server: Dict[str, Any]) -> Dict[str, Any]:
        name = server["name"]
        client = self._clients.get(name)
        running = bool(client and client.process and client.process.poll() is None)
        if client and not running:
            self._errors.setdefault(name, client.last_error or "MCP server exited")
            self._clients.pop(name, None)
            client = None
        if not server["enabled"]:
            status = "disabled"
        elif running:
            status = "connected"
        elif self._errors.get(name):
            status = "error"
        else:
            status = "stopped"
        tools = []
        if client and running:
            tools = [{
                "name": tool.get("name", ""), "description": tool.get("description", ""),
                "input_schema": tool.get("inputSchema") or {}, "annotations": tool.get("annotations") or {},
            } for tool in client.tools]
        command_parts = []
        if server.get("command"):
            command_parts = [server["command"], *server.get("args", [])]
        elif server.get("url"):
            command_parts = [server["url"]]
        return {
            "id": name, "name": name, "transport": server["transport"], "enabled": server["enabled"],
            "running": running, "status": status, "description": server.get("description", ""),
            "source": server.get("source", "custom"), "preset_id": server.get("preset_id"),
            "title": preset_display(server.get("preset_id"))[0] or name,
            "logo_url": preset_display(server.get("preset_id"))[1],
            "hosted": any("mcp-remote" in str(a) for a in server.get("args", [])) or server["transport"] in ("http", "sse"),
            "command_display": _mask_command_display(command_parts), "cwd": server.get("cwd"),
            "env_keys": list((server.get("env") or {}).keys()), "env": mask_env(server.get("env")),
            "tools": tools, "tools_count": len(tools),
            "error": self._errors.get(name) or (client.last_error if client else None),
            "server_info": client.server_info if client else {},
        }

    def connect(self, name: str, timeout: float = 45.0) -> Dict[str, Any]:
        servers = self._servers()
        server = servers.get(name)
        if server is None:
            raise KeyError(f"Connector not found: {name}")
        if not server["enabled"]:
            raise ValueError("Connector is disabled in mcp.json")
        if server["transport"] in ("http", "sse"):
            if not server.get("url"):
                raise ValueError("HTTP connector has no url")
            with self._lock:
                existing = self._clients.get(name)
                if existing and existing.process and existing.process.poll() is None \
                        and self._signatures.get(name) == self._signature(server):
                    return self._summary(server)
                self.disconnect(name)
                from arena.tools.mcp import McpHttpClient, McpSseClient
                cls = McpSseClient if server["transport"] == "sse" else McpHttpClient
                client = cls(expand_env_value(server["url"]),
                             {k: expand_env_value(v) for k, v in (server.get("headers") or {}).items()})
                if client.start(timeout=timeout):
                    self._clients[name] = client
                    self._signatures[name] = self._signature(server)
                    self._errors.pop(name, None)
                else:
                    self._errors[name] = client.last_error or "MCP server did not answer"
                return self._summary(server)
        if not server.get("command"):
            raise ValueError("STDIO connector has no command")
        with self._lock:
            existing = self._clients.get(name)
            if existing and existing.process and existing.process.poll() is None \
                    and self._signatures.get(name) == self._signature(server):
                return self._summary(server)
            self.disconnect(name)
            env = expand_env(server.get("env"))
            # ${VAR} in args may name the entry's own env (keeps keys out of the visible command line).
            lookup = {**os.environ, **env}
            command = [expand_env_value(server["command"], lookup),
                       *[expand_env_value(arg, lookup) for arg in server.get("args", [])]]
            cwd = expand_env_value(server["cwd"]) if server.get("cwd") else str(self._workspace_provider())
        # A browser sign-in (mcp-remote) waits for the user, so give it longer, and
        # start outside the lock: the connector list stays usable meanwhile.
        browser_sign_in = any("mcp-remote" in str(arg) for arg in server.get("args", []))
        if browser_sign_in and timeout < 180.0:
            timeout = 180.0
        client = McpStdioClient(command=command, env=env, cwd=cwd)
        ok = client.start(timeout=timeout)
        with self._lock:
            if ok:
                self._clients[name] = client
                self._signatures[name] = self._signature(server)
                self._errors.pop(name, None)
            else:
                error = client.last_error or "MCP server did not start"
                if browser_sign_in and re.search(r"Authentication required|Browser opened|authoriz", error, re.I):
                    error = ("Sign-in was not finished in your browser. Press Connect to open it again; "
                             "after you approve, the connection is kept.")
                self._errors[name] = error
            return self._summary(server)

    def disconnect(self, name: str) -> None:
        client = self._clients.pop(name, None)
        self._signatures.pop(name, None)
        if client:
            client.stop()

    def set_enabled(self, name: str, enabled: bool) -> Dict[str, Any]:
        data = read_config(self._config_path)
        servers = data.setdefault("mcpServers", {})
        if name not in servers:
            raise KeyError(f"Connector not found: {name}")
        entry = servers[name]
        if not isinstance(entry, dict):
            raise ValueError("Connector entry must be a JSON object")
        entry["disabled"] = not bool(enabled)
        entry.pop("enabled", None)
        save_config(data, self._config_path)
        if not enabled:
            with self._lock:
                self.disconnect(name)
        return self.list()

    def remove(self, name: str) -> Dict[str, Any]:
        data = read_config(self._config_path)
        servers = data.setdefault("mcpServers", {})
        if name not in servers:
            raise KeyError(f"Connector not found: {name}")
        with self._lock:
            self.disconnect(name)
        servers.pop(name, None)
        save_config(data, self._config_path)
        self._errors.pop(name, None)
        return self.list()

    def add_entry(self, name: str, entry: Dict[str, Any], overwrite: bool = False) -> Dict[str, Any]:
        name = validate_server_name(name)
        data = read_config(self._config_path)
        servers = data.setdefault("mcpServers", {})
        if name in servers and not overwrite:
            raise ValueError(f"Connector already exists: {name}")
        normalize_server_entry(name, entry)
        with self._lock:
            self.disconnect(name)
        servers[name] = entry
        save_config(data, self._config_path)
        self._errors.pop(name, None)
        return self.list()

    def add_cli(self, name: str, command_line: str, env: Optional[Dict[str, Any]] = None,
                cwd: Optional[str] = None, description: str = "") -> Dict[str, Any]:
        if re.match(r"^https?://\S+$", command_line.strip(), re.I):
            # A URL is a remote/local HTTP MCP server; the env lines become its HTTP headers.
            entry: Dict[str, Any] = {"url": command_line.strip()}
            if env:
                entry["headers"] = {str(k): str(v) for k, v in env.items()}
            if description:
                entry["description"] = description
            return self.add_entry(name, entry, overwrite=False)
        command, args = parse_cli_command(command_line)
        entry = {"command": command, "args": args}
        if env:
            entry["env"] = {str(k): str(v) for k, v in env.items()}
        if cwd:
            entry["cwd"] = cwd
        if description:
            entry["description"] = description
        return self.add_entry(name, entry, overwrite=False)

    def install_preset(self, preset_id: str, values: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        name, entry = build_preset_entry(preset_id, self._workspace_provider(), values or {})
        return dict(self.add_entry(name, entry, overwrite=False), name=name)

    def ensure_started(self, timeout: float = 30.0) -> Dict[str, Dict[str, Any]]:
        try:
            servers = self._servers()
        except ValueError:
            return {}
        for server in servers.values():
            if server.get("enabled") and server.get("transport") in ("stdio", "http", "sse"):
                try:
                    self.connect(server["name"], timeout=timeout)
                except Exception:
                    continue
        return self.tool_map()

    def tool_map(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            servers = {}
            try:
                servers = self._servers()
            except ValueError:
                pass
            self._drop_stale(servers)
            out: Dict[str, Dict[str, Any]] = {}
            for server_name, client in list(self._clients.items()):
                if not client.process or client.process.poll() is not None:
                    self._errors[server_name] = client.last_error or "MCP server exited"
                    self._clients.pop(server_name, None)
                    continue
                for tool in client.tools:
                    original = str(tool.get("name") or "")
                    if not original:
                        continue
                    alias = f"mcp__{_sanitize_alias_part(server_name)}__{_sanitize_alias_part(original)}"
                    base_alias, n = alias, 2
                    while alias in out:
                        alias = f"{base_alias}_{n}"
                        n += 1
                    out[alias] = {
                        "alias": alias, "server": server_name, "tool": original,
                        "description": tool.get("description") or "",
                        "input_schema": tool.get("inputSchema") or {},
                        "annotations": tool.get("annotations") or {},
                        "client": client,
                    }
            return out

    def call(self, alias: str, arguments: Dict[str, Any]) -> str:
        entry = self.tool_map().get(alias)
        if entry is None:
            # A server may have been enabled after the map was built.
            entry = self.ensure_started().get(alias)
        if entry is None:
            raise KeyError(f"MCP tool is not available: {alias}")
        return entry["client"].call_tool(entry["tool"], arguments or {}, timeout=90)

    @staticmethod
    def guide(tool_map: Dict[str, Dict[str, Any]], limit: int = 14000) -> str:
        if not tool_map:
            return ""
        lines = [
            "\nExternal MCP connector tools are also available. Call one exactly like this, with valid JSON inside <arguments>:",
            "<tool name=\"mcp__server__tool\"><arguments>{\"argument\": \"value\"}</arguments></tool>",
        ]
        for alias, item in tool_map.items():
            schema = json.dumps(item.get("input_schema") or {}, ensure_ascii=False, separators=(",", ":"))
            if len(schema) > 900:
                schema = schema[:900] + "…"
            desc = " ".join(str(item.get("description") or "").split())[:500]
            lines.append(f"- {alias}: {desc}\n  inputSchema: {schema}")
            if sum(len(x) + 1 for x in lines) > limit:
                lines.append("- … more MCP tools omitted from this prompt; use the tools listed above.")
                break
        return "\n".join(lines) + "\n"

    def shutdown(self) -> None:
        with self._lock:
            for name in list(self._clients):
                self.disconnect(name)


def open_config_file(path: Optional[Path] = None) -> Path:
    target = ensure_config_file(path)
    if os.name == "nt":
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])
    return target
