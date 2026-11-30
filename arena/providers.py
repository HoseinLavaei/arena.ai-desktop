"""Bring-your-own-key AI providers (v1.7.0).

The user adds an endpoint and an API key (OpenAI, Gemini, OpenRouter, Grok,
Qwen, a local Ollama, any OpenAI-compatible server, or Anthropic's own API).
This module lists the provider's models, guesses what each one can do (chat,
tools, vision), can verify tool calling with one tiny request, and streams
chat completions.  Nothing here talks to arena.ai: these chats never touch an
Arena account, and they work while signed out.

Keys are stored encrypted (Windows DPAPI via arena.crypto) in providers.json
in the profile folder and are never returned by the API.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlparse
import secrets
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import requests

from arena import crypto
from arena.config import CONFIG_DIR

PROVIDERS_FILE = CONFIG_DIR / "providers.json"
_lock = threading.RLock()

# kind "openai" = the OpenAI chat-completions wire format, which nearly every
# vendor and local server speaks; "anthropic" = Anthropic's Messages API.
PRESETS: Dict[str, Dict[str, Any]] = {
    "openai": {"name": "OpenAI", "base_url": "https://api.openai.com/v1", "org": "openai",
               "keys_url": "https://platform.openai.com/api-keys"},
    "gemini": {"name": "Google Gemini (AI Studio)", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "org": "google", "keys_url": "https://aistudio.google.com/apikey"},
    "openrouter": {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "org": "",
                   "keys_url": "https://openrouter.ai/keys"},
    "anthropic": {"name": "Anthropic (Claude)", "base_url": "https://api.anthropic.com/v1", "org": "anthropic",
                  "kind": "anthropic", "keys_url": "https://console.anthropic.com/settings/keys"},
    "xai": {"name": "xAI (Grok)", "base_url": "https://api.x.ai/v1", "org": "xai", "keys_url": "https://console.x.ai"},
    "groq": {"name": "Groq", "base_url": "https://api.groq.com/openai/v1", "org": "",
             "keys_url": "https://console.groq.com/keys"},
    "deepseek": {"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "org": "deepseek",
                 "keys_url": "https://platform.deepseek.com/api_keys"},
    "mistral": {"name": "Mistral", "base_url": "https://api.mistral.ai/v1", "org": "mistral",
                "keys_url": "https://console.mistral.ai/api-keys"},
    "qwen": {"name": "Qwen (Alibaba Cloud Model Studio)", "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
             "org": "alibaba", "keys_url": "https://modelstudio.console.alibabacloud.com"},
    "moonshot": {"name": "Kimi (Moonshot AI)", "base_url": "https://api.moonshot.ai/v1", "org": "",
                 "keys_url": "https://platform.moonshot.ai/console/api-keys"},
    "together": {"name": "Together AI", "base_url": "https://api.together.xyz/v1", "org": "",
                 "keys_url": "https://api.together.ai/settings/api-keys"},
    "fireworks": {"name": "Fireworks AI", "base_url": "https://api.fireworks.ai/inference/v1", "org": "",
                  "keys_url": "https://fireworks.ai/account/api-keys"},
    "nvidia": {"name": "NVIDIA NIM", "base_url": "https://integrate.api.nvidia.com/v1", "org": "nvidia",
               "keys_url": "https://build.nvidia.com"},
    "perplexity": {"name": "Perplexity", "base_url": "https://api.perplexity.ai", "org": "",
                   "keys_url": "https://www.perplexity.ai/settings/api",
                   # Perplexity has no /models endpoint.
                   "models": ["sonar", "sonar-pro", "sonar-reasoning-pro", "sonar-deep-research"]},
    "zen": {"name": "OpenCode Zen", "base_url": "https://opencode.ai/zen/v1", "org": "",
            "keys_url": "https://opencode.ai/auth"},
    "zai": {"name": "Z.ai (GLM)", "base_url": "https://api.z.ai/api/paas/v4", "org": "",
            "keys_url": "https://z.ai/manage-apikey/apikey-list"},
    "cerebras": {"name": "Cerebras", "base_url": "https://api.cerebras.ai/v1", "org": "",
                 "keys_url": "https://cloud.cerebras.ai"},
    "huggingface": {"name": "Hugging Face Inference", "base_url": "https://router.huggingface.co/v1", "org": "",
                    "keys_url": "https://huggingface.co/settings/tokens"},
    "sambanova": {"name": "SambaNova", "base_url": "https://api.sambanova.ai/v1", "org": "",
                  "keys_url": "https://cloud.sambanova.ai/apis"},
    "vercel": {"name": "Vercel AI Gateway", "base_url": "https://ai-gateway.vercel.sh/v1", "org": "",
               "keys_url": "https://vercel.com/dashboard/ai-gateway"},
    "ollama": {"name": "Ollama (this computer)", "base_url": "http://127.0.0.1:11434/v1", "org": "", "key_optional": True},
    "lmstudio": {"name": "LM Studio (this computer)", "base_url": "http://127.0.0.1:1234/v1", "org": "", "key_optional": True},
    "custom": {"name": "Custom (OpenAI-compatible)", "base_url": "", "org": "", "key_optional": True},
}

TOOL_STATES = ("verified", "yes", "likely", "unknown", "no", "failed")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")

# Models that are not text chat (embeddings, speech, image/video/music
# generators, realtime-only).  They stay out of the chat picker.
_NOT_CHAT = re.compile(
    r"embed|rerank|moderation|whisper|transcri|tts|speech|audio|realtime|-live|live-|lyria|veo|imagen|"
    r"dall-e|gpt-image|-image|image-|nano-banana|flux|stable-diffusion|sdxl|\baqa\b|robotics|computer-use|"
    r"decision|genie|guard|omni-moderation|babbage|davinci-002|text-search|similarity", re.I)
_TOOLS_LIKELY = re.compile(
    r"gpt-4|gpt-5|gpt-oss|\bo[134](-|$)|gemini|claude|grok|mistral|magistral|codestral|devstral|ministral|"
    r"qwen|deepseek|llama-?3\.[1-9]|llama-?4|kimi|glm|command-r|command-a|hermes|nemotron|sonar", re.I)
_VISION = re.compile(r"gpt-4o|gpt-4\.1|gpt-5|gemini|claude|grok-4|vision|llava|pixtral|qwen.*vl|-vl\b|llama-4|kimi-k2\.5", re.I)
_REASONING = re.compile(r"\bo[134](-|$)|gpt-5|reasoner|\br1\b|-r1|thinking|gemini-(2\.5|3|4)|claude-(opus|sonnet)-4|"
                        r"grok-(3-mini|4)|magistral|qwq|reasoning", re.I)


def _utf8_lines(resp):
    """Event-stream lines as they arrive, decoded as UTF-8.  requests' iter_lines
    waits for 512 bytes (or EOF) before yielding and guesses Latin-1 for text/*."""
    raw = resp.raw
    if getattr(raw, "chunked", False) or resp.headers.get("Content-Encoding") or not hasattr(raw, "read1"):
        chunks = resp.iter_content(chunk_size=None)  # one piece per HTTP chunk, gzip decoded
    else:
        chunks = iter(lambda: raw.read1(65536), b"")  # endless plain stream: whatever has arrived
    buf = b""
    for chunk in chunks:
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            yield line.rstrip(b"\r").decode("utf-8", "replace")
    if buf:
        yield buf.decode("utf-8", "replace")


class ProviderError(Exception):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- storage


def _read() -> Dict[str, Any]:
    try:
        data = json.loads(PROVIDERS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(data: Dict[str, Any]) -> None:
    PROVIDERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PROVIDERS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(PROVIDERS_FILE)


def _seal(secret: str) -> str:
    return crypto.encrypt(secret.encode("utf-8")).decode("ascii") if secret else ""


def _unseal(blob: str) -> str:
    if not blob:
        return ""
    try:
        return crypto.decrypt(blob.encode("ascii")).decode("utf-8")
    except Exception:  # noqa: BLE001 - a key sealed on another machine/user cannot be read
        return ""


def onboarding() -> Optional[str]:
    return _read().get("onboarding")


def set_onboarding(choice: str) -> None:
    if choice not in ("arena", "own"):
        raise ValueError("choice must be 'arena' or 'own'")
    with _lock:
        data = _read()
        data["onboarding"] = choice
        _write(data)


def _hint(key: str) -> str:
    return ("…" + key[-4:]) if len(key) >= 8 else ("set" if key else "")


def public(p: Dict[str, Any]) -> Dict[str, Any]:
    """A provider as the UI may see it: never the key itself."""
    out = {k: v for k, v in p.items() if k != "key"}
    out["key_hint"] = _hint(_unseal(p.get("key") or ""))
    out["has_key"] = bool(p.get("key"))
    return out


def all_providers() -> List[Dict[str, Any]]:
    return [p for p in (_read().get("providers") or []) if isinstance(p, dict) and p.get("id")]


def get(pid: str) -> Optional[Dict[str, Any]]:
    """The stored provider with its key decrypted into api_key, or None."""
    for p in all_providers():
        if p["id"] == pid:
            return dict(p, api_key=_unseal(p.get("key") or ""))
    return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:32] or "provider"


def _clean_base(url: str) -> str:
    url = str(url or "").strip().rstrip("/")
    if not re.match(r"^https?://[^\s/]+", url, re.I):
        raise ValueError("Endpoint must start with http:// or https://")
    for suffix in ("/chat/completions", "/models"):
        if url.lower().endswith(suffix):
            url = url[: -len(suffix)]
    return url


def _manual_models(raw: Any) -> List[str]:
    items = raw if isinstance(raw, list) else re.split(r"[,\n]", str(raw or ""))
    return [str(m).strip() for m in items if str(m).strip()][:200]


def normalize(payload: Dict[str, Any], existing: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Validate a provider sent by the UI; returns the record to store (key sealed)."""
    existing = existing or {}
    preset_id = str(payload.get("preset") or existing.get("preset") or "custom")
    preset = PRESETS.get(preset_id)
    if preset is None:
        raise ValueError(f"Unknown provider type: {preset_id}")
    name = " ".join(str(payload.get("name") or existing.get("name") or preset["name"]).split())[:60]
    base = _clean_base(payload.get("base_url") or existing.get("base_url") or preset["base_url"])
    key = payload.get("api_key")
    sealed = _seal(str(key).strip()) if isinstance(key, str) and key.strip() else existing.get("key", "")
    if not sealed and not preset.get("key_optional"):
        raise ValueError(f"{preset['name']} needs an API key")
    manual = _manual_models(payload["models"]) if "models" in payload else existing.get("manual_models") \
        or list(preset.get("models") or [])
    return {
        "id": existing.get("id") or "",
        "preset": preset_id,
        "kind": preset.get("kind", "openai"),
        "name": name,
        "base_url": base,
        "key": sealed,
        "enabled": bool(payload.get("enabled", existing.get("enabled", True))),
        "manual_models": manual,
        "models": existing.get("models") or [],
        "models_at": existing.get("models_at") or 0,
        "probes": existing.get("probes") or {},
    }


def upsert(payload: Dict[str, Any]) -> Dict[str, Any]:
    with _lock:
        data = _read()
        providers = [p for p in data.get("providers") or [] if isinstance(p, dict)]
        pid = str(payload.get("id") or "")
        existing = next((p for p in providers if p.get("id") == pid), None) if pid else None
        if pid and existing is None:
            raise KeyError(pid)
        record = normalize(payload, existing)
        if existing is None:
            base_id, n = _slug(payload.get("preset") or record["name"]), 2
            taken = {p.get("id") for p in providers}
            record["id"] = base_id
            while record["id"] in taken:
                record["id"] = f"{base_id}-{n}"
                n += 1
            providers.append(record)
        else:
            if (existing.get("base_url"), existing.get("key")) != (record["base_url"], record["key"]):
                record.update(models=[], models_at=0, probes={})  # another endpoint/key: old list is stale
            providers[providers.index(existing)] = record
        data["providers"] = providers
        _write(data)
        return record


def remove(pid: str) -> bool:
    with _lock:
        data = _read()
        before = data.get("providers") or []
        after = [p for p in before if p.get("id") != pid]
        data["providers"] = after
        _write(data)
        return len(after) != len(before)


def _update(pid: str, **fields) -> None:
    with _lock:
        data = _read()
        for p in data.get("providers") or []:
            if p.get("id") == pid:
                p.update(fields)
        _write(data)


# ---------------------------------------------------------------- HTTP


def _headers(p: Dict[str, Any]) -> Dict[str, str]:
    key = p.get("api_key") or ""
    if p.get("kind") == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    if p.get("preset") == "openrouter":
        h.update({"HTTP-Referer": "https://github.com/PlayzAe/arena.ai-desktop", "X-Title": "Arena Desktop"})
    return h


def _error_text(resp) -> str:
    try:
        data = resp.json()
    except ValueError:
        text = (resp.text or "").strip()
        if "<html" in text[:500].lower() or text.lower().startswith("<!doctype"):
            title = re.search(r"<title>(.*?)</title>", text, re.I | re.S)
            return title.group(1).strip()[:120] if title else "the server sent an error page"
        return text[:300]
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        err = data.get("error", data)
        if isinstance(err, dict):
            return str(err.get("message") or err.get("type") or err)[:300]
        return str(err)[:300]
    return str(data)[:300]


def _raise_for(resp) -> None:
    if resp.status_code < 400:
        return
    detail = _error_text(resp)
    status = resp.status_code
    if status in (401, 403):
        msg = f"The provider rejected the API key (HTTP {status})."
    elif status == 404:
        msg = "Endpoint or model not found (HTTP 404). Check the endpoint URL and model name."
    elif status == 429:
        wait = resp.headers.get("Retry-After")
        msg = "Rate limit or quota reached (HTTP 429)" + (f"; retry in {wait}s." if wait else ".")
    elif status >= 500:
        msg = f"The provider had a server error (HTTP {status}). Try again in a moment."
    else:
        msg = f"The provider refused the request (HTTP {status})."
    raise ProviderError(f"{msg} {detail}".strip(), status)


def _get(p: Dict[str, Any], path: str, timeout: float = 20):
    try:
        resp = requests.get(p["base_url"].rstrip("/") + path, headers=_headers(p), timeout=timeout)
    except requests.RequestException as e:
        raise ProviderError(f"Could not reach {p['base_url']}: {type(e).__name__}") from e
    _raise_for(resp)
    return resp


def _post(p: Dict[str, Any], path: str, body: Dict[str, Any], stream: bool = False, timeout=(15, 300)):
    try:
        resp = requests.post(p["base_url"].rstrip("/") + path, headers=_headers(p), json=body,
                             stream=stream, timeout=timeout)
    except requests.RequestException as e:
        raise ProviderError(f"Could not reach {p['base_url']}: {type(e).__name__}") from e
    if resp.status_code >= 400:
        try:
            _raise_for(resp)
        finally:
            resp.close()
    return resp


# ---------------------------------------------------------------- models


def model_info(raw: Dict[str, Any], p: Dict[str, Any]) -> Dict[str, Any]:
    """One model with what it can do: kind, tools, vision, reasoning, context."""
    mid = str(raw.get("id") or "")
    if mid.startswith("models/"):
        mid = mid[len("models/"):]  # Gemini's OpenAI-compatible list prefixes ids
    name = str(raw.get("name") or raw.get("display_name") or mid)
    arch = raw.get("architecture") if isinstance(raw.get("architecture"), dict) else {}
    outs = [str(x) for x in arch.get("output_modalities") or []]
    ins = [str(x) for x in arch.get("input_modalities") or []]
    params = raw.get("supported_parameters")
    kind = "chat"
    if (outs and "text" not in outs) or (not outs and _NOT_CHAT.search(mid)):
        kind = "other"
    if p.get("kind") == "anthropic":
        tools = "yes"
    elif isinstance(params, list):
        tools = "yes" if "tools" in params else "no"
    elif _TOOLS_LIKELY.search(mid) and not re.search(r"gemma|embed", mid, re.I):
        tools = "likely"
    else:
        tools = "unknown"
    available = (p.get("availability") or {}).get(mid, "unknown")
    probe = (p.get("probes") or {}).get(mid)
    if probe in ("verified", "failed"):
        tools = probe
    return {
        "id": mid, "name": name, "kind": kind, "tools": tools, "available": available,
        "vision": ("image" in ins) if ins else bool(_VISION.search(mid)),
        "reasoning": bool(_REASONING.search(mid)),
        "context": (raw.get("context_length") or raw.get("context_window") or raw.get("max_model_len")
                    or raw.get("max_context_length") or raw.get("inputTokenLimit")),
    }


def _list_models(p: Dict[str, Any]) -> List[Dict[str, Any]]:
    path = "/models?limit=1000" if p.get("kind") == "anthropic" else "/models"
    try:
        data = _get(p, path).json()
    except ValueError:
        raise ProviderError("The endpoint did not return a model list (not JSON).")
    items = data.get("data") if isinstance(data, dict) else data
    if isinstance(data, dict) and not isinstance(items, list):
        items = data.get("models")  # some local servers (Ollama native shape)
    raws = [m for m in (items or []) if isinstance(m, dict) and (m.get("id") or m.get("name"))]
    for m in raws:
        m.setdefault("id", m.get("name"))
    return raws


def fetch_models(p: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ask the provider for its models.  Manual ids are added; an endpoint
    without a /models list still works when the user typed model ids.

    A bare host such as https://example.com is retried as /v1. When that is
    where the list lives, p["base_url"] is updated so chats use it too.
    p["list_error"] says why the list could not be read, if it could not."""
    raws: List[Dict[str, Any]] = []
    err: Optional[ProviderError] = None
    try:
        raws = _list_models(p)
    except ProviderError as e:
        err = e
    if not raws and not urlparse(p["base_url"]).path.strip("/"):
        versioned = dict(p, base_url=p["base_url"].rstrip("/") + "/v1")
        try:
            raws = _list_models(versioned)
        except ProviderError:
            pass  # keep the first error: it describes what the user typed
        if raws:
            p["base_url"], err = versioned["base_url"], None
    p["list_error"] = str(err) if err else ""
    if p.get("preset") == "gemini" and raws:
        _gemini_details(p, raws)
    seen = {str(m["id"]).removeprefix("models/") for m in raws}
    raws += [{"id": m} for m in p.get("manual_models") or [] if m not in seen]
    if not raws and err:
        raise err
    models = [model_info(m, p) for m in raws]
    rank = {"verified": 0, "yes": 0, "likely": 1, "unknown": 2, "no": 3, "failed": 3}
    models.sort(key=lambda m: (m["kind"] != "chat", rank.get(m["tools"], 2), m["name"].lower()))
    return models


def _gemini_details(p: Dict[str, Any], raws: List[Dict[str, Any]]) -> None:
    """Gemini's OpenAI-compatible list has no limits; its native list has the
    context window and which models can chat at all.  Best effort."""
    native = dict(p, kind="gemini-native", base_url=re.sub(r"/openai/?$", "", p["base_url"]))
    try:
        resp = requests.get(native["base_url"] + "/models?pageSize=1000",
                            headers={"x-goog-api-key": p.get("api_key") or ""}, timeout=20)
        items = resp.json().get("models") or [] if resp.status_code < 400 else []
    except (requests.RequestException, ValueError, AttributeError):
        return
    info = {str(m.get("name", "")).removeprefix("models/"): m for m in items if isinstance(m, dict)}
    for raw in raws:
        meta = info.get(str(raw["id"]).removeprefix("models/"))
        if not meta:
            continue
        raw["inputTokenLimit"] = meta.get("inputTokenLimit")
        if "generateContent" not in (meta.get("supportedGenerationMethods") or []):
            raw["architecture"] = {"output_modalities": ["audio"]}  # live/embedding-only: not a chat model


def refresh_models(pid: str) -> List[Dict[str, Any]]:
    p = get(pid)
    if p is None:
        raise KeyError(pid)
    models = fetch_models(p)
    _update(pid, models=models, models_at=int(time.time()), base_url=p["base_url"])
    return models


def _availability(p: Dict[str, Any], model: str) -> str:
    """One tiny request: does this key get answers from this model?"""
    if p.get("kind") == "anthropic":
        return "ok"
    body = {"model": model, "messages": [{"role": "user", "content": "Reply with OK."}], "max_tokens": 8}
    try:
        _post(p, "/chat/completions", body, timeout=(10, 40)).close()
        return "ok"
    except ProviderError as e:
        text = str(e).lower()
        if e.status == 429:
            return "limited"
        if e.status in (400, 403, 404) and re.search(r"not (available|found|supported)|no longer|does not exist|"
                                                     r"permission|access|unknown model|invalid model", text):
            return "unavailable"
        if e.status in (401,):
            raise  # the key itself is wrong: stop checking
        return "busy" if (e.status >= 500 or not e.status) else "unavailable"


def check_models(pid: str, limit: int = 80) -> Dict[str, str]:
    """Ping every chat model of a provider (3 at a time) and remember which ones
    this key can use; the model picker then hides the unavailable ones."""
    from concurrent.futures import ThreadPoolExecutor
    p = get(pid)
    if p is None:
        raise KeyError(pid)
    ids = [m["id"] for m in p.get("models") or [] if m.get("kind") == "chat"][:limit]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(zip(ids, pool.map(lambda mid: _availability(p, mid), ids)))
    availability = dict(p.get("availability") or {}, **results)
    models = [dict(m, available=availability.get(m.get("id"), m.get("available", "unknown"))) for m in p.get("models") or []]
    _update(pid, availability=availability, models=models)
    return results


def catalog() -> List[Dict[str, Any]]:
    """Chat models of every enabled provider, for the model picker."""
    out = []
    for p in all_providers():
        if not p.get("enabled", True):
            continue
        org = PRESETS.get(p.get("preset"), {}).get("org", "")
        for m in p.get("models") or []:
            if m.get("kind") != "chat" or m.get("available") == "unavailable":
                continue
            out.append(dict(m, provider=p["id"], provider_name=p.get("name"), org=org,
                            uid=f"byok:{p['id']}:{m['id']}"))
    return out


def parse_uid(uid: str) -> Tuple[str, str]:
    """'byok:<provider>:<model>' -> (provider, model).  Model ids may contain ':'."""
    parts = str(uid or "").split(":", 2)
    if len(parts) != 3 or parts[0] != "byok" or not parts[1] or not parts[2]:
        raise ValueError(f"Not a provider model id: {uid!r}")
    return parts[1], parts[2]


def tools_state(pid: str, model: str) -> str:
    p = get(pid) or {}
    for m in p.get("models") or []:
        if m.get("id") == model:
            return m.get("tools") or "unknown"
    return (p.get("probes") or {}).get(model) or "unknown"


PROBE_TOOL = {"type": "function", "function": {
    "name": "get_current_time", "description": "Returns the current time.",
    "parameters": {"type": "object", "properties": {}}}}


def probe_tools(pid: str, model: str) -> bool:
    """Verify tool calling with one tiny request; remembered per model."""
    p = get(pid)
    if p is None:
        raise KeyError(pid)
    calls: List[Dict[str, Any]] = []
    try:
        for kind, value in stream_chat(p, model, [{"role": "user", "content":
                                                   "Call the get_current_time tool now. Reply with nothing else."}],
                                       tools=[PROBE_TOOL]):
            if kind == "tool_calls":
                calls = value
        ok = any((c.get("function") or {}).get("name") == "get_current_time" for c in calls)
    except ProviderError as e:
        if e.status in (401, 403, 404, 429) or e.status >= 500 or not e.status:
            raise  # key, quota or network problem: says nothing about tool support
        ok = False
    state = "verified" if ok else "failed"
    probes = dict(p.get("probes") or {}, **{model: state})
    models = [dict(m, tools=state) if m.get("id") == model else m for m in p.get("models") or []]
    _update(pid, probes=probes, models=models)
    return ok


# ---------------------------------------------------------------- chat


def stream_chat(p: Dict[str, Any], model: str, messages: List[Dict[str, Any]],
                tools: Optional[List[Dict[str, Any]]] = None,
                should_stop: Optional[Callable[[], bool]] = None) -> Iterator[Tuple[str, Any]]:
    """Stream one completion in OpenAI message format.

    Yields ("text", str), ("reasoning", str), ("usage", dict) and, at the end,
    ("tool_calls", [OpenAI tool_call dicts]) when the model asked for tools.
    Provider-specific extras on a tool call (Gemini's thought_signature) are
    kept so they can be sent back on the next request."""
    if p.get("kind") == "anthropic":
        yield from _anthropic_stream(p, model, messages, tools, should_stop)
        return
    body: Dict[str, Any] = {"model": model, "messages": messages, "stream": True,
                            "stream_options": {"include_usage": True}}
    if tools:
        body["tools"] = tools
    for delay in (2, 5, None):
        try:
            resp = _post(p, "/chat/completions", body, stream=True)
            break
        except ProviderError as e:
            if delay is None or e.status not in (500, 502, 503, 504) or (should_stop and should_stop()):
                raise
            time.sleep(delay)
    left = rate_limits(resp.headers)
    if left:
        yield "limits", left
    calls: List[Dict[str, Any]] = []
    try:
        for line in _utf8_lines(resp):
            if should_stop and should_stop():
                break
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if not isinstance(chunk, dict):
                continue
            if chunk.get("error"):
                err = chunk["error"]
                raise ProviderError(str(err.get("message") if isinstance(err, dict) else err)[:300])
            if chunk.get("usage"):
                yield "usage", chunk["usage"]
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or choice.get("message") or {}
                thought = delta.get("reasoning_content") or delta.get("reasoning")
                if isinstance(thought, str) and thought:
                    yield "reasoning", thought
                if isinstance(delta.get("content"), str) and delta["content"]:
                    yield "text", delta["content"]
                for tc in delta.get("tool_calls") or []:
                    _merge_tool_call(calls, tc)
    finally:
        resp.close()
    if calls:
        yield "tool_calls", [{k: v for k, v in c.items() if k != "index"} for c in calls]


def rate_limits(headers) -> Dict[str, str]:
    """Remaining requests/tokens the provider reports (OpenAI, Groq, OpenRouter, xAI ... send
    x-ratelimit-remaining-*; Gemini sends none, so nothing is shown for it)."""
    out = {}
    for key, label in (("x-ratelimit-remaining-requests", "requests"), ("x-ratelimit-remaining-tokens", "tokens"),
                       ("x-ratelimit-remaining", "requests"), ("x-ratelimit-reset-requests", "requests reset in"),
                       ("x-ratelimit-reset-tokens", "tokens reset in"), ("retry-after", "retry after")):
        value = (headers or {}).get(key)
        if value is not None and label not in out:
            out[label] = str(value)
    return out


def _merge_tool_call(calls: List[Dict[str, Any]], tc: Dict[str, Any]) -> None:
    """OpenAI streams one call in pieces keyed by index; Gemini sends whole
    calls without an index (and finish_reason "stop"), keyed by id."""
    idx, cid = tc.get("index"), tc.get("id")
    slot = None
    if idx is not None:
        slot = next((c for c in calls if c["index"] == idx), None)
    elif cid:
        slot = next((c for c in calls if c["id"] == cid), None)
    if slot is None:
        slot = {"index": idx if idx is not None else -1 - len(calls), "id": cid or f"call_{len(calls) + 1}",
                "type": "function", "function": {"name": "", "arguments": ""}}
        calls.append(slot)
    fn = tc.get("function") or {}
    if fn.get("name") and not slot["function"]["name"]:
        slot["function"]["name"] = fn["name"]
    if fn.get("arguments"):
        args = fn["arguments"]
        slot["function"]["arguments"] += args if isinstance(args, str) else json.dumps(args)
    if cid:
        slot["id"] = cid
    if tc.get("extra_content"):
        slot["extra_content"] = tc["extra_content"]


def _to_anthropic(messages: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    system, out = [], []
    for m in messages:
        role = m.get("role")
        if role == "system":
            system.append(str(m.get("content") or ""))
            continue
        if role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.get("tool_call_id"), "content": str(m.get("content") or "")}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
            continue
        content: Any = m.get("content") or ""
        if role == "assistant" and m.get("tool_calls"):
            blocks = [{"type": "text", "text": content}] if content else []
            for c in m["tool_calls"]:
                try:
                    args = json.loads((c.get("function") or {}).get("arguments") or "{}")
                except ValueError:
                    args = {}
                blocks.append({"type": "tool_use", "id": c.get("id"), "name": (c.get("function") or {}).get("name"),
                               "input": args if isinstance(args, dict) else {}})
            content = blocks
        out.append({"role": "assistant" if role == "assistant" else "user", "content": content})
    return "\n\n".join(s for s in system if s), out


def _anthropic_stream(p, model, messages, tools, should_stop):
    system, msgs = _to_anthropic(messages)
    body: Dict[str, Any] = {"model": model, "messages": msgs, "max_tokens": 8192, "stream": True}
    if system:
        body["system"] = system
    if tools:
        body["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                          "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}}
                         for t in tools]
    resp = _post(p, "/messages", body, stream=True)
    calls: Dict[int, Dict[str, Any]] = {}
    try:
        for line in _utf8_lines(resp):
            if should_stop and should_stop():
                break
            if not line or not line.startswith("data:"):
                continue
            try:
                ev = json.loads(line[5:].strip())
            except ValueError:
                continue
            etype = ev.get("type")
            if etype == "error":
                raise ProviderError(str((ev.get("error") or {}).get("message") or ev)[:300])
            if etype == "content_block_start" and (ev.get("content_block") or {}).get("type") == "tool_use":
                block = ev["content_block"]
                calls[ev.get("index", len(calls))] = {"id": block.get("id"), "type": "function",
                                                      "function": {"name": block.get("name"), "arguments": ""}}
            elif etype == "content_block_delta":
                d = ev.get("delta") or {}
                if d.get("type") == "text_delta":
                    yield "text", d.get("text", "")
                elif d.get("type") == "thinking_delta":
                    yield "reasoning", d.get("thinking", "")
                elif d.get("type") == "input_json_delta" and ev.get("index") in calls:
                    calls[ev["index"]]["function"]["arguments"] += d.get("partial_json", "")
            elif etype == "message_delta" and ev.get("usage"):
                yield "usage", ev["usage"]
    finally:
        resp.close()
    if calls:
        yield "tool_calls", [calls[i] for i in sorted(calls)]


def complete(p: Dict[str, Any], model: str, messages: List[Dict[str, Any]],
             tools: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Non-streaming helper: {"text", "tool_calls", "usage"}."""
    text, calls, usage = [], [], {}
    for kind, value in stream_chat(p, model, messages, tools):
        if kind == "text":
            text.append(value)
        elif kind == "tool_calls":
            calls = value
        elif kind == "usage":
            usage = value
    return {"text": "".join(text), "tool_calls": calls, "usage": usage}


# ---------------------------------------------------------------- local OpenAI-compatible server settings


def server_settings() -> Dict[str, Any]:
    """Settings of the local OpenAI-compatible endpoint; creates its key once."""
    with _lock:
        data = _read()
        srv = data.get("openai_server") if isinstance(data.get("openai_server"), dict) else {}
        if not _unseal(srv.get("key") or ""):
            srv["key"] = _seal("sk-arena-" + secrets.token_urlsafe(24))
            data["openai_server"] = srv
            _write(data)
        return {"enabled": bool(srv.get("enabled")), "port": int(srv.get("port") or 20141),
                "key": _unseal(srv["key"])}


def save_server_settings(enabled: Optional[bool] = None, port: Optional[int] = None,
                         rotate_key: bool = False) -> Dict[str, Any]:
    server_settings()
    with _lock:
        data = _read()
        srv = data["openai_server"]
        if enabled is not None:
            srv["enabled"] = bool(enabled)
        if port is not None:
            port = int(port)
            if not 1024 <= port <= 65535:
                raise ValueError("Port must be between 1024 and 65535")
            srv["port"] = port
        if rotate_key:
            srv["key"] = _seal("sk-arena-" + secrets.token_urlsafe(24))
        _write(data)
    return server_settings()
