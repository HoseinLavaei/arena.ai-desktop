"""Optional external components (v5.5): detection + guided installation.

The app itself is a single EXE and needs none of these for normal chats.
They unlock specific features and are installed only on explicit request:

- cloudflared  - Agent Gateway (temporary Cloudflare Quick Tunnel).
                 One official .exe, version + SHA-256 pinned below,
                 verified after download, kept in <config>/bin.
- Node.js      - local MCP servers started with npx. Detection + winget
                 or the official download page.
- Python       - local MCP servers run as Python scripts. Same deal.
- WebView2     - the app window itself. Detection + Microsoft bootstrapper.
- uv, Docker   - MCP servers started with uvx / docker (v1.8.0).

Package installs try winget, then Chocolatey; with neither, the user picks
PowerShell (official script, uv only) or the download page.

Nothing here ever downloads or runs anything silently.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from arena.config import CONFIG_DIR

BIN_DIR = CONFIG_DIR / "bin"

CLOUDFLARED_VERSION = "2026.10.7"
CLOUDFLARED_URL = (f"https://github.com/cloudflare/cloudflared/releases/download/"
                   f"{CLOUDFLARED_VERSION}/cloudflared-windows-amd64.exe")
CLOUDFLARED_SHA256 = "2493dbc168923bb3e59e5e7716f71deced92992eea9acd6e9d74f84ac7751343"
CLOUDFLARED_SIZE = 55390512

WEBVIEW2_BOOTSTRAPPER_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
NODE_DOWNLOAD_URL = "https://nodejs.org/en/download"
PYTHON_DOWNLOAD_URL = "https://www.python.org/downloads/windows/"

_lock = threading.Lock()
_jobs: Dict[str, Dict[str, Any]] = {}
_version_cache: Dict[str, Any] = {}


def _is_windows() -> bool:
    return sys.platform.startswith("win")


def cloudflared_path() -> Optional[Path]:
    managed = BIN_DIR / ("cloudflared.exe" if _is_windows() else "cloudflared")
    if managed.is_file():
        return managed
    found = shutil.which("cloudflared")
    return Path(found) if found else None


def _run_version(args: List[str], cache_key: str) -> Optional[str]:
    if cache_key in _version_cache:
        return _version_cache[cache_key]
    version = None
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=8)
        text = (proc.stdout or proc.stderr or "").strip().splitlines()
        if text:
            version = text[0].strip()[:80]
    except Exception:
        version = None
    _version_cache[cache_key] = version
    return version


def _webview2_version() -> Optional[str]:
    if not _is_windows():
        return None
    try:
        import winreg
    except Exception:
        return None
    client = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (0, getattr(winreg, "KEY_WOW64_32KEY", 0)):
            try:
                with winreg.OpenKey(root, client, 0, winreg.KEY_READ | view) as key:
                    value, _ = winreg.QueryValueEx(key, "pv")
                    if value and str(value) != "0.0.0.0":
                        return str(value)
            except OSError:
                continue
    return None


# How each package can be installed: winget id, Chocolatey id, official
# PowerShell one-liner (shown in a visible window) and the download page.
PACKAGES: Dict[str, Dict[str, str]] = {
    "node": {"winget": "OpenJS.NodeJS.LTS", "choco": "nodejs-lts", "url": "https://nodejs.org/en/download"},
    "python": {"winget": "Python.Python.3.12", "choco": "python312", "url": "https://www.python.org/downloads/windows/"},
    "uv": {"winget": "astral-sh.uv", "choco": "uv", "url": "https://docs.astral.sh/uv/getting-started/installation/",
           "script": "irm https://astral.sh/uv/install.ps1 | iex"},
    "docker": {"winget": "Docker.DockerDesktop", "choco": "docker-desktop",
               "url": "https://docs.docker.com/desktop/setup/install/windows-install/"},
}


def install_methods(cid: str) -> List[str]:
    """Usable ways to install a package here, best first."""
    pkg = PACKAGES.get(cid)
    if not pkg:
        return []
    methods = []
    if _is_windows():
        if shutil.which("winget"):
            methods.append("winget")
        if shutil.which("choco"):
            methods.append("choco")
        if pkg.get("script") and (shutil.which("powershell") or shutil.which("pwsh")):
            methods.append("powershell")
    return methods + ["browser"]


def _package_entry(cid: str, name: str, purpose: str, exe: Optional[str], version_args: List[str], note: str) -> Dict[str, Any]:
    methods = install_methods(cid)
    auto = next((m for m in methods if m in ("winget", "choco")), None)
    sources = {"winget": f"winget ({PACKAGES[cid]['winget']})", "choco": f"Chocolatey ({PACKAGES[cid]['choco']})"}
    return {
        "id": cid, "name": name, "purpose": purpose,
        "installed": exe is not None,
        "version": _run_version([exe, *version_args], cid) if exe else None,
        "path": exe,
        "install_kind": auto or ("choose" if len(methods) > 1 else "link"),
        "methods": methods,
        "source": sources.get(auto or "", PACKAGES[cid]["url"]),
        "note": note,
    }


def detect() -> List[Dict[str, Any]]:
    """Current status of every known component (cheap enough for a settings tab)."""
    cf = cloudflared_path()
    cf_version = _run_version([str(cf), "--version"], "cloudflared") if cf else None
    node = shutil.which("node")
    python = shutil.which("py") or shutil.which("python")
    webview2 = _webview2_version()
    return [
        {
            "id": "cloudflared", "name": "cloudflared (Cloudflare Tunnel)",
            "purpose": "Agent Gateway: the temporary secure tunnel that lets the Arena "
                       "Agent reach MCP servers on this computer.",
            "installed": cf is not None,
            "version": (cf_version or "").replace("cloudflared version ", "") or None,
            "path": str(cf) if cf else None,
            "install_kind": "download" if _is_windows() else "unsupported",
            "size_mb": round(CLOUDFLARED_SIZE / 1048576),
            "source": "github.com/cloudflare/cloudflared (official release, SHA-256 verified)",
            "note": "Single file, no administrator rights. Some antivirus tools flag "
                    "cloudflared because tunnel tools are dual-use; this copy is the "
                    "official Cloudflare build and its checksum is verified.",
        },
        _package_entry("node", "Node.js", "Local MCP servers installed with npx (most presets).",
                       node, ["--version"], "Only needed if you add npx-based MCP servers."),
        _package_entry("python", "Python", "Local MCP servers that run as Python scripts.", python, ["--version"],
                       "The app carries its own Python internally; user MCP scripts use the system one."),
        _package_entry("uv", "uv (Astral)", "MCP servers started with uvx: Git, Fetch, Blender, Tripo, Ghidra and more.",
                       shutil.which("uvx") or shutil.which("uv"), ["--version"],
                       "Small single tool; no administrator rights with winget or PowerShell."),
        _package_entry("docker", "Docker Desktop", "MCP servers shipped as containers (GitHub's official server).",
                       shutil.which("docker"), ["--version"],
                       "Large install; needs WSL 2 and a restart. Only for Docker-based presets."),
        {
            "id": "webview2", "name": "Microsoft Edge WebView2 Runtime",
            "purpose": "Renders the app window and the arena.ai session window.",
            "installed": webview2 is not None,
            "version": webview2,
            "path": None,
            "install_kind": "bootstrapper" if _is_windows() else "unsupported",
            "source": "Microsoft (Evergreen bootstrapper)",
            "note": "Comes with Windows 11 and Microsoft Edge; almost always present.",
        },
    ]


def install_status() -> Dict[str, Any]:
    with _lock:
        return {"jobs": {cid: dict(job) for cid, job in _jobs.items()}}


def _set_job(cid: str, **updates: Any) -> None:
    with _lock:
        job = _jobs.setdefault(cid, {"id": cid, "state": "idle", "progress": 0, "error": None})
        job.update(updates)


def _download(url: str, dest: Path, cid: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "ArenaDesktop-Components"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(dest, "wb") as fh:
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if total:
                    _set_job(cid, progress=min(99, int(done * 100 / total)))


def _install_cloudflared() -> None:
    cid = "cloudflared"
    try:
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        tmp = BIN_DIR / "cloudflared.download"
        _download(CLOUDFLARED_URL, tmp, cid)
        digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
        if digest != CLOUDFLARED_SHA256:
            tmp.unlink(missing_ok=True)
            _set_job(cid, state="error", progress=0,
                     error="Downloaded file failed SHA-256 verification and was deleted.")
            return
        target = BIN_DIR / "cloudflared.exe"
        os.replace(tmp, target)
        _version_cache.pop("cloudflared", None)
        _set_job(cid, state="done", progress=100, error=None)
    except Exception as e:  # network/disk/AV problems: report, never crash
        _set_job(cid, state="error", progress=0, error=f"{type(e).__name__}: {e}")


def _spawn_console(args: List[str]) -> None:
    """Run an installer in its own visible console so the user sees and can answer it."""
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if _is_windows() else 0
    subprocess.Popen(args, creationflags=flags, close_fds=True)


def _install_package(cid: str, method: str) -> None:
    pkg = PACKAGES[cid]
    try:
        if method == "winget":
            _spawn_console(["winget", "install", "-e", "--id", pkg["winget"],
                            "--accept-source-agreements", "--accept-package-agreements"])
        elif method == "choco":
            # Chocolatey needs administrator rights: Windows shows its UAC prompt.
            _spawn_console(["powershell", "-NoProfile", "-Command",
                            "Start-Process choco -Verb RunAs -ArgumentList 'install','" + pkg["choco"] + "','-y'"])
        elif method == "powershell":
            _spawn_console(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-NoExit", "-Command", pkg["script"]])
        _set_job(cid, state="installer_started", progress=100, error=None,
                 hint="Finish the installer window, then press Check again.")
    except Exception as e:
        _set_job(cid, state="error", progress=0, error=f"{type(e).__name__}: {e}")


def _spawn_detached(args: List[str]) -> None:
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) if _is_windows() else 0
    subprocess.Popen(args, creationflags=flags, close_fds=True)


def _install_winget(cid: str, package: str) -> None:
    try:
        _spawn_detached(["winget", "install", "-e", "--id", package,
                         "--accept-source-agreements", "--accept-package-agreements"])
        _set_job(cid, state="installer_started", progress=100, error=None,
                 hint="Complete the installer window; this page detects it afterwards.")
    except Exception as e:
        _set_job(cid, state="error", progress=0, error=f"{type(e).__name__}: {e}")


def _install_webview2() -> None:
    cid = "webview2"
    try:
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        dest = BIN_DIR / "MicrosoftEdgeWebview2Setup.exe"
        _download(WEBVIEW2_BOOTSTRAPPER_URL, dest, cid)
        _spawn_detached([str(dest)])
        _set_job(cid, state="installer_started", progress=100, error=None,
                 hint="Complete the Microsoft installer, then restart Arena Desktop.")
    except Exception as e:
        _set_job(cid, state="error", progress=0, error=f"{type(e).__name__}: {e}")


def start_install(cid: str, method: Optional[str] = None) -> Dict[str, Any]:
    """Kick off installation; returns immediately with the job, a URL to open, or
    {"choose": [...]} when nothing can install it without asking the user how."""
    components = {c["id"]: c for c in detect()}
    comp = components.get(cid)
    if comp is None:
        return {"ok": False, "error": f"Unknown component: {cid}"}
    if comp["installed"]:
        return {"ok": True, "already": True}
    if cid in PACKAGES:
        methods = comp.get("methods") or ["browser"]
        if method is None and comp["install_kind"] in ("winget", "choco"):
            method = comp["install_kind"]
        if method is None:
            if methods == ["browser"]:
                return {"ok": True, "open_url": PACKAGES[cid]["url"]}
            return {"ok": True, "choose": methods, "name": comp["name"], "url": PACKAGES[cid]["url"]}
        if method not in methods:
            return {"ok": False, "error": f"{method} is not available on this computer."}
        if method == "browser":
            return {"ok": True, "open_url": PACKAGES[cid]["url"]}
        _install_package(cid, method)
        return {"ok": True, "method": method}
    kind = comp["install_kind"]
    if kind == "unsupported":
        return {"ok": False, "error": "Automatic installation is only supported on Windows."}
    with _lock:
        current = _jobs.get(cid) or {}
        if current.get("state") == "downloading":
            return {"ok": True, "already": True}
    _set_job(cid, state="downloading", progress=0, error=None)
    if cid == "cloudflared":
        threading.Thread(target=_install_cloudflared, daemon=True).start()
    elif cid == "webview2":
        threading.Thread(target=_install_webview2, daemon=True).start()
    else:
        return {"ok": False, "error": f"No installer for: {cid}"}
    return {"ok": True}


def repair_node() -> Dict[str, Any]:
    """Reinstall Node.js over a broken copy (npm missing files). Visible console, user can watch."""
    if not shutil.which("winget"):
        return {"ok": False, "error": "winget is not available. Download Node.js from nodejs.org and run its installer; choose Repair."}
    _spawn_console(["winget", "install", "-e", "--id", PACKAGES["node"]["winget"], "--force",
                    "--accept-source-agreements", "--accept-package-agreements"])
    _set_job("node", state="installer_started", progress=100, error=None)
    return {"ok": True, "method": "winget"}
