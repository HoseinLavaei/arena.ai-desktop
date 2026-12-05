# Arena Desktop web backend, part 12: your own AI providers (v1.7.0).
# API keys and endpoints the user adds (OpenAI-compatible, Gemini, Anthropic,
# local Ollama ...), their chats, and the local OpenAI-compatible endpoint.
#
# These chats never reach arena.ai: they are saved with source "byok", are
# visible on every account (and while signed out), and an Arena chat cannot
# switch to a provider model or the other way round.
#
# Not a standalone module: arena/web/app.py runs the parts in order inside
# its own namespace, so names from earlier parts are in scope.

import hashlib

from arena import providers
from arena import openai_server
from arena.config import CONFIG_DIR

_BYOK_MAX_TOOLS = 128  # OpenAI's limit on functions per request; most providers accept it

_BYOK_TOOLS = [
    ("ls", "List files and folders.", {"path": ("string", "Folder relative to the project folder, e.g. .")}, ["path"]),
    ("read_file", "Read a text file. Optionally only some lines.",
     {"path": ("string", "File path"), "start_line": ("integer", "First line (1-based)"),
      "end_line": ("integer", "Last line")}, ["path"]),
    ("search", "Search file contents for a text or regex.",
     {"pattern": ("string", "Text or regex"), "path": ("string", "Folder to search, e.g. .")}, ["pattern"]),
    ("write_file", "Create or overwrite a file with the whole content.",
     {"path": ("string", "File path"), "content": ("string", "Complete file content")}, ["path", "content"]),
    ("edit_file", "Replace one exact piece of text in a file.",
     {"path": ("string", "File path"), "old_text": ("string", "Exact text to replace"),
      "new_text": ("string", "Replacement")}, ["path", "old_text", "new_text"]),
    ("mkdir", "Create a folder.", {"path": ("string", "Folder path")}, ["path"]),
    ("delete", "Delete a file or folder.", {"path": ("string", "Path")}, ["path"]),
    ("run_cmd", "Run a command in the project folder on the user's computer.",
     {"cmd": ("string", "Command line"),
      "background": ("boolean", "Keep a server or watcher running and return its first output")}, ["cmd"]),
    ("stop_cmd", "Stop a background command started with run_cmd.", {"id": ("string", "Its id, e.g. bg1")}, ["id"]),
]


def _byok_local_tool_specs():
    specs = []
    for name, desc, props, required in _BYOK_TOOLS:
        specs.append({"type": "function", "function": {
            "name": name, "description": desc,
            "parameters": {"type": "object", "required": required,
                           "properties": {k: {"type": t, "description": d} for k, (t, d) in props.items()}}}})
    return specs


def _clean_schema(schema):
    """Drop JSON-Schema keywords some providers (Gemini) refuse in tool parameters."""
    if isinstance(schema, dict):
        return {k: _clean_schema(v) for k, v in schema.items() if not k.startswith("$")}
    if isinstance(schema, list):
        return [_clean_schema(v) for v in schema]
    return schema


def _byok_mcp_tool_specs(mcp_tools: dict, room: int):
    """MCP tools as functions.  Returns (specs, {function name: alias})."""
    specs, names = [], {}
    for alias, entry in list(mcp_tools.items())[:max(0, room)]:
        name = alias if len(alias) <= 64 else "mcp_" + hashlib.sha1(alias.encode()).hexdigest()[:16]
        params = _clean_schema(entry.get("input_schema") or {})
        if params.get("type") != "object":
            params = {"type": "object", "properties": {}}
        params.setdefault("properties", {})
        specs.append({"type": "function", "function": {
            "name": name, "parameters": params,
            "description": (f"[{entry['server']} MCP] " + str(entry.get("description") or entry["tool"]))[:1024]}})
        names[name] = alias
    return specs, names


def _byok_skills(root) -> dict:
    """Agent Skills (folders with a SKILL.md) the user installed: the profile's skills folder
    for every project, plus .arena/skills and .claude/skills inside the project folder."""
    found = {}
    bases = [CONFIG_DIR / "skills"]
    if root:
        bases += [Path(root) / ".arena" / "skills", Path(root) / ".claude" / "skills"]
    for base in bases:
        try:
            entries = sorted(base.iterdir()) if base.is_dir() else []
        except OSError:
            continue
        for folder in entries[:200]:
            skill = folder / "SKILL.md"
            if not skill.is_file():
                continue
            try:
                head = skill.read_text(encoding="utf-8", errors="replace")[:4000]
            except OSError:
                continue
            meta = dict(re.findall(r"(?m)^(name|description):\s*(.+?)\s*$", head.split("---", 2)[1] if head.startswith("---") else ""))
            name = re.sub(r"[^a-z0-9_-]+", "-", (meta.get("name") or folder.name).lower()).strip("-")[:64]
            if name:
                found[name] = {"path": skill, "description": meta.get("description", "").strip("\"'")[:300]}
    return found


def _byok_system_prompt(root, mode, has_mcp: bool, skills: dict) -> str:
    text = ("You are an AI assistant running inside Arena Desktop on the user's own computer. "
            f"With the provided tools you can work on files in this folder: {root} "
            "(paths are relative to it) and run commands there. "
            f"Permission mode: {permissions.MODES[mode]}. {agent.MODE_NOTES[mode]} "
            "Read a file before editing it; write_file takes the whole file. Batch independent tool calls. "
            "When the task is done, reply with a short summary. "
            "Only do the work the user actually asked for: for greetings, questions or plain chat just answer "
            "in text. Never create files, install packages (npm, pip ...) or run commands unless the user "
            "asked for that work in this conversation.")
    if has_mcp:
        text += (" Tools named mcp__<server>__<tool> come from programs the user connected over MCP "
                 "(for example a debugger, a game engine or Blender); use them to work with those programs.")
    if skills:
        text += ("\nInstalled skills (call use_skill with the name to load its instructions before doing that kind of task):\n"
                 + "\n".join(f"- {n}: {s['description']}" for n, s in skills.items()))
    memory, _hash = _memory_block(root)
    return (memory + text) if memory else text


def _byok_history(messages, budget_chars: int = 0):
    """Earlier turns as plain messages, newest last.  With a budget, the oldest
    turns are left out so the request fits the model's context window."""
    out = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        text = str(m.get("text") or m.get("content") or "").strip()
        if m.get("role") == "user" and text:
            out.append({"role": "user", "content": text})
        elif m.get("role") == "assistant" and text:
            out.append({"role": "assistant", "content": text})
    if budget_chars:
        total, keep = 0, []
        for m in reversed(out):
            total += len(m["content"])
            if total > budget_chars:
                break
            keep.append(m)
        keep.reverse()
        while keep and keep[0]["role"] != "user":
            keep.pop(0)  # start on a user turn
        return keep
    return out


def _byok_slash_skill(message: str, skills: dict):
    """'/name rest' at the start of a message picks an installed skill.
    Returns (text to send, skill name or None)."""
    m = re.match(r"^/([A-Za-z0-9_-]+)(?:\s+(.*))?$", message, re.S)
    if not m or m.group(1).lower() not in skills:
        return message, None
    return (m.group(2) or "Apply this skill.").strip(), m.group(1).lower()


def _byok_tool_params(args: dict) -> dict:
    """JSON arguments -> the string params LocalTools expects from its tag protocol."""
    out = {}
    for key, value in (args or {}).items():
        if isinstance(value, bool):
            out[key] = "true" if value else "false"
        elif isinstance(value, (list, dict)):
            out[key] = json.dumps(value, ensure_ascii=False)
        elif value is not None:
            out[key] = str(value)
    return out


_BYOK_MULTI = ("battle", "side-by-side", "merge")


def _byok_request(data: dict, chat_id) -> bool:
    if str(data.get("model_id") or "").startswith("byok:"):
        return True
    # Own-key Battle picks its models itself, so the request carries no id.
    if str(data.get("mode") or "") in _BYOK_MULTI and _own_mode():
        return True
    if isinstance(chat_id, str) and _validate_chat_id(chat_id):
        return ((_load_chat(chat_id) or {}).get("source") == "byok")
    return False


def _byok_chat(data: dict):
    """One turn with the user's own provider; same SSE events as /api/chat."""
    message = (data.get("message") or "").strip()
    chat_id = data.get("chat_id") or str(uuid.uuid4())
    if not isinstance(chat_id, str) or not _validate_chat_id(chat_id):
        return jsonify({"error": "Invalid chat ID", "code": "bad_request"}), 400
    if not _own_mode():
        return jsonify({"error": "Arena Desktop is set to use your Arena.ai account. To chat with your own API "
                                 "keys, switch to them in Settings → AI providers.", "code": "mode_arena"}), 400
    if _chat_generating(chat_id):
        return jsonify({"error": "This chat is still working on the previous message.", "code": "busy"}), 409
    existing = _load_chat(chat_id) or {}
    started = any(isinstance(m, dict) and m.get("role") in ("user", "assistant") for m in existing.get("messages") or [])
    if started and existing.get("source") != "byok":
        return jsonify({"error": "This chat runs on Arena. Start a new chat to use your own API key.",
                        "code": "unsupported_selection"}), 400
    mode = str(data.get("mode") or existing.get("mode") or "direct")
    if mode in _BYOK_MULTI:
        return _byok_multi(data, chat_id, existing, message, mode)
    uid = str(data.get("model_id") or existing.get("model_a") or "")
    if not uid.startswith("byok:"):
        return jsonify({"error": "This chat uses your own API key. Pick one of your provider models "
                                 "or start a new chat for Arena.", "code": "unsupported_selection"}), 400
    try:
        pid, model = providers.parse_uid(uid)
    except ValueError as e:
        return jsonify({"error": str(e), "code": "bad_request"}), 400
    prov = providers.get(pid)
    if prov is None or not prov.get("enabled", True):
        return jsonify({"error": "That provider was removed or turned off. Check Settings → AI providers.",
                        "code": "unsupported_selection"}), 400
    chat_ws = _chosen_ws()
    tool_state = providers.tools_state(pid, model)
    tools_on = data.get("tools") is True and chat_ws is not None and tool_state not in ("no", "failed")
    history = list(existing.get("messages") or [])
    title = existing.get("title") or _smart_title(message)
    display = f"{model} · {prov.get('name')}"
    names = {"a": display, "b": None}
    _stop.clear()
    _chat_stop_event(chat_id).clear()

    def generate():
        _tl.error = None
        yield _sse({"type": "meta", "dual": False, "mode": "direct", "modality": "text", "chat_id": chat_id,
                    "permission_mode": _perm_mode(), "names": names, "byok": True})
        ctx = next((m.get("context") for m in prov.get("models") or [] if m.get("id") == model), None)
        # ~4 characters per token; history gets 60% of the window, the rest is for tools and the reply.
        budget = int((ctx or 32000) * 4 * 0.6)
        earlier = _byok_history(history)
        convo = _byok_history(history, budget)
        if len(convo) < len(earlier):
            yield _sse({"type": "notice", "text": f"Auto-compact: the {len(earlier) - len(convo)} oldest messages "
                                                  "were left out so the chat fits this model's context window."})
        all_skills = _byok_skills(chat_ws)
        sent, picked = _byok_slash_skill(message, all_skills)
        convo.append({"role": "user", "content": sent})
        if picked:
            convo.insert(0, {"role": "system", "content": f"Follow the skill \"{picked}\" for this request:\n"
                             + all_skills[picked]["path"].read_text(encoding="utf-8", errors="replace")[:30000]})
            yield _sse({"type": "notice", "text": f"Using skill: {picked}"})
        history.append({"role": "user", "text": message})
        specs, mcp_names, mcp_tools, root, mode, lt = [], {}, {}, None, _perm_mode(), None
        skills, usage, limits = {}, {"in": 0, "out": 0}, {}
        if tools_on:
            root = _workspace_dir()
            root.mkdir(parents=True, exist_ok=True)
            lt = agent.LocalTools(root)
            yield _sse({"type": "agent", "root": str(root), "mode": mode, "dual": False})
            try:
                mcp_tools = CONNECTORS.ensure_started(timeout=30)
            except Exception as e:  # noqa: BLE001
                yield _sse({"type": "notice", "text": f"MCP connectors are unavailable for this turn: {e}"})
            specs = _byok_local_tool_specs()
            skills = _byok_skills(root)
            if skills:
                specs.append({"type": "function", "function": {
                    "name": "use_skill", "description": "Load the full instructions of an installed skill.",
                    "parameters": {"type": "object", "required": ["name"],
                                   "properties": {"name": {"type": "string", "enum": sorted(skills)}}}}})
            mcp_specs, mcp_names = _byok_mcp_tool_specs(mcp_tools, _BYOK_MAX_TOOLS - len(specs))
            specs += mcp_specs
            if len(mcp_tools) > len(mcp_specs):
                yield _sse({"type": "notice", "level": "warn",
                            "text": f"Only {len(mcp_specs)} of {len(mcp_tools)} MCP tools fit in one request "
                                    f"({_BYOK_MAX_TOOLS} max). Disable connectors you do not need."})
            convo.insert(1 if picked else 0,
                         {"role": "system", "content": _byok_system_prompt(root, mode, bool(mcp_names), skills)})
        elif data.get("tools") is True and tool_state in ("no", "failed"):
            yield _sse({"type": "notice", "text": f"{model} cannot use tools, so it cannot edit files on this "
                                                  "computer. Chatting without Workspace Sync."})
        stop_evt = getattr(_tl, "stop_event", None)
        should_stop = lambda: _stop.is_set() or bool(stop_evt and stop_evt.is_set())  # noqa: E731
        full, reasoning, tool_log = "", "", []
        turn = {"chat_id": chat_id}  # holds this turn's undo checkpoint
        for _round in range(agent.MAX_ROUNDS):
            calls, round_usage = [], {}
            try:
                for kind, value in providers.stream_chat(prov, model, convo, specs or None, should_stop):
                    if kind == "text":
                        full += value
                        yield _sse({"type": "text", "model": "a", "text": value})
                    elif kind == "reasoning":
                        reasoning += value
                        yield _sse({"type": "reasoning", "model": "a", "text": value})
                    elif kind == "tool_calls":
                        calls = value
                    elif kind == "usage":
                        round_usage = value  # providers repeat the running total; keep the last
                    elif kind == "limits":
                        limits = value
            except providers.ProviderError as e:
                yield _sse({"type": "error", "code": "provider", "message": str(e), "retry": e.status in (429, 500, 502, 503)})
                break
            usage["in"] += int(round_usage.get("prompt_tokens") or round_usage.get("input_tokens") or 0)
            usage["out"] += int(round_usage.get("completion_tokens") or round_usage.get("output_tokens") or 0)
            if not calls or should_stop() or not tools_on:
                break
            convo.append({"role": "assistant", "content": full or None, "tool_calls": calls})
            for call in calls:
                fname = (call.get("function") or {}).get("name") or ""
                try:
                    args = json.loads((call.get("function") or {}).get("arguments") or "{}")
                except ValueError:
                    args = None
                output = yield from _byok_run_tool(fname, args, lt, mode, mcp_names, mcp_tools, tool_log, turn, skills)
                convo.append({"role": "tool", "tool_call_id": call.get("id"), "content": output})
            if full and not full.endswith("\n"):
                full += "\n\n"
        else:
            yield _sse({"type": "notice", "level": "warn",
                        "text": f"Stopped after {agent.MAX_ROUNDS} tool rounds. Send 'continue' to go on."})
        note = _byok_usage_note(pid, model, usage, limits)
        if note:
            yield _sse({"type": "notice", "text": note})
        reply = {"role": "assistant", "text": full.strip(), "text_b": "", "names": names}
        if usage["in"] or usage["out"]:
            reply["usage"] = dict(usage, **({"limits": limits} if limits else {}))
        if reasoning:
            reply["reasoning"] = reasoning
        if tool_log:
            reply["tools"] = tool_log
        if not full.strip() and _tl.error:
            reply["error"] = _tl.error
        ckpt = (turn.get("_checkpoint_a") or {}).get("id")
        if ckpt:
            reply["checkpoints"] = {"a": ckpt}
        history.append(reply)
        _save_chat(chat_id, title=title, messages=history, mode="direct", modality="text", model_a=uid,
                   source="byok", tools_guide=bool(tools_on) or bool(existing.get("tools_guide")),
                   workspace=str(chat_ws) if chat_ws is not None else None)
        yield _sse({"type": "done", "text_a": full, "text_b": "", "dual": False, "chat_id": chat_id,
                    "history_chars": _history_chars(history), "msg_index": len(history) - 1,
                    **({"checkpoints": reply["checkpoints"]} if ckpt else {})})

    return Response(stream_with_context(_sse_wrap(generate(), chat_id=chat_id, workspace_dir=chat_ws)),
                    mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _byok_usage_note(pid, model, usage, limits) -> str:
    """Tokens this reply used, how full the context is, and the provider's rate-limit headroom.
    Billing stays with the provider; Arena's daily balance is not involved."""
    if not (usage["in"] or usage["out"]):
        return ""
    text = f"Tokens this reply: {usage['in']:,} in · {usage['out']:,} out"
    ctx = next((m.get("context") for m in (providers.get(pid) or {}).get("models") or [] if m.get("id") == model), None)
    if ctx:
        text += f" · context window {int(ctx):,} tokens"
    if limits:
        text += " · rate limit: " + ", ".join((f"{k} {v}" if ("reset" in k or "retry" in k) else f"{v} {k} left") for k, v in limits.items())
    return text


def _byok_run_tool(fname, args, lt, mode, mcp_names, mcp_tools, tool_log, turn, skills=None):
    """Run one native tool call under the permission mode; yields SSE, returns the text for the model."""
    call_id = f"t{uuid.uuid4().hex[:10]}"
    if not isinstance(args, dict):
        return "Error: the tool arguments were not a JSON object."
    alias = mcp_names.get(fname)
    if alias:
        entry = mcp_tools[alias]
        info = {"tool": alias, "model": "a", "mcp": True, "server": entry["server"], "mcp_tool": entry["tool"],
                "summary": f"MCP {entry['server']}: {entry['tool']}", "rel": entry["server"],
                "path": json.dumps(args, ensure_ascii=False)[:4000], "inside": True, "id": call_id}
        yield _sse(dict(info, type="tool_call"))
        read_only = (entry.get("annotations") or {}).get("readOnlyHint") is True
        answer = yield from _permit(mode, "read_file" if read_only else "run_cmd", info)
        if answer == "allow":
            try:
                output = CONNECTORS.call(alias, agent.coerce_mcp_arguments(
                    {"name": alias, "params": args}, entry.get("input_schema")))
                ok = not str(output).startswith(("MCP Error:", "Error: MCP tool"))
            except Exception as e:  # noqa: BLE001
                ok, output = False, f"{type(e).__name__}: {e}"
            status = "ok" if ok else "error"
        else:
            ok, output = False, ""
            status = "denied by the user" if answer == "deny" else "blocked by the permission mode"
    elif fname == "use_skill" and skills:
        skill = skills.get(str(args.get("name") or ""))
        info = {"tool": "use_skill", "model": "a", "summary": f"Skill: {args.get('name')}", "rel": "skill",
                "path": str(skill["path"]) if skill else "", "inside": True, "id": call_id}
        yield _sse(dict(info, type="tool_call"))
        try:
            ok, output = (True, skill["path"].read_text(encoding="utf-8", errors="replace")[:30000]) if skill \
                else (False, f"No skill named {args.get('name')!r}. Installed: {', '.join(sorted(skills))}")
        except OSError as e:
            ok, output = False, str(e)
        status = "ok" if ok else "error"
    elif fname in {name for name, *_ in _BYOK_TOOLS}:
        call = {"name": fname, "params": _byok_tool_params(args)}
        try:
            info = dict(lt.describe(call), model="a", id=call_id)
        except Exception as e:  # noqa: BLE001 - e.g. a path outside every allowed folder
            return f"Error: {e}"
        yield _sse(dict(info, type="tool_call"))
        answer = yield from _permit(mode, fname, info)
        if answer == "allow":
            if fname in ("write_file", "edit_file", "delete"):
                _checkpoint_capture(turn, "a", info)
            if fname == "run_cmd":
                ok, output = yield from _run_cmd_live(lt, call, "a", call_id)
            else:
                ok, output = lt.run(call)
            status = "ok" if ok else "error"
        else:
            ok, output = False, ""
            status = "denied by the user" if answer == "deny" else "blocked by the permission mode"
    else:
        return f"Error: unknown tool {fname!r}."
    output = agent.trim_output(str(output or ""))
    yield _sse({"type": "tool_result", "model": "a", "tool": info["tool"], "id": call_id,
                "ok": ok, "status": status, "output": output[:4000]})
    tool_log.append({"tool": info["tool"], "summary": info.get("summary"), "lane": "a", "id": call_id,
                     "ok": ok, "status": status, "output": _history_output(output) if ok else ""})
    return output if status in ("ok", "error") else f"The tool call was not run: {status}."


# ---------------------------------------------------------------- routes


def _providers_payload():
    return {"presets": [{"id": k, **{f: v.get(f) for f in ("name", "base_url", "org", "keys_url", "kind", "key_optional")}}
                        for k, v in providers.PRESETS.items()],
            "providers": [providers.public(p) for p in providers.all_providers()],
            "models": providers.catalog(),
            "onboarding": providers.onboarding()}


@app.route("/api/providers", methods=["GET", "POST"])
def api_providers():
    if request.method == "GET":
        return jsonify(_providers_payload())
    body = request.get_json(silent=True) or {}
    try:
        record = providers.upsert(body)
        if providers.onboarding() is None:
            providers.set_onboarding("own")  # adding a key before choosing means: use my keys
    except KeyError:
        return jsonify({"error": "Provider not found"}), 404
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    note = None
    if body.get("refresh", True):
        try:
            providers.refresh_models(record["id"])
        except providers.ProviderError as e:
            note = str(e)
    return jsonify(dict(_providers_payload(), ok=True, id=record["id"], warning=note))


@app.route("/api/providers/test", methods=["POST"])
def api_providers_test():
    """Check an endpoint and key without saving them; lists the models."""
    body = request.get_json(silent=True) or {}
    stored = providers.get(str(body.get("id") or "")) if body.get("id") else None
    try:
        record = providers.normalize(body, stored)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    record["api_key"] = (body.get("api_key") or "").strip() or (stored or {}).get("api_key", "")
    try:
        models = providers.fetch_models(record)
    except providers.ProviderError as e:
        return jsonify({"ok": False, "error": str(e)})
    chat = [m for m in models if m["kind"] == "chat"]
    return jsonify({"ok": True, "models": models, "chat_count": len(chat),
                    "base_url": record["base_url"], "list_error": record.get("list_error", ""),
                    "tools_count": sum(1 for m in chat if m["tools"] in ("yes", "likely", "verified"))})


@app.route("/api/providers/<pid>/delete", methods=["POST"])
def api_providers_delete(pid):
    if not providers.remove(pid):
        return jsonify({"error": "Provider not found"}), 404
    return jsonify(dict(_providers_payload(), ok=True))


@app.route("/api/providers/<pid>/models", methods=["POST"])
def api_providers_models(pid):
    try:
        providers.refresh_models(pid)
    except KeyError:
        return jsonify({"error": "Provider not found"}), 404
    except providers.ProviderError as e:
        return jsonify({"error": str(e)}), 502
    return jsonify(dict(_providers_payload(), ok=True))


@app.route("/api/providers/<pid>/check-models", methods=["POST"])
def api_providers_check_models(pid):
    try:
        results = providers.check_models(pid)
    except KeyError:
        return jsonify({"error": "Provider not found"}), 404
    except providers.ProviderError as e:
        return jsonify({"error": str(e)}), 502
    return jsonify(dict(_providers_payload(), ok=True, results=results))


@app.route("/api/providers/<pid>/probe", methods=["POST"])
def api_providers_probe(pid):
    model = str((request.get_json(silent=True) or {}).get("model") or "")
    if not model:
        return jsonify({"error": "model is required"}), 400
    try:
        ok = providers.probe_tools(pid, model)
    except KeyError:
        return jsonify({"error": "Provider not found"}), 404
    except providers.ProviderError as e:
        return jsonify({"error": str(e)}), 502
    return jsonify(dict(_providers_payload(), ok=True, tools=ok))


@app.route("/api/skills", methods=["GET", "POST"])
def api_skills():
    """Skills for own-key chats: folders with a SKILL.md in the profile (all projects)."""
    if request.method == "POST":
        content = str((request.get_json(silent=True) or {}).get("content") or "")
        head = content.split("---", 2)[1] if content.startswith("---") and content.count("---") >= 2 else ""
        name = (dict(re.findall(r"(?m)^(name):\s*(.+?)\s*$", head)).get("name") or "").strip("\"'")
        name = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-")[:64]
        if not name or len(content) > 200_000:
            return jsonify({"error": "Paste a SKILL.md that starts with ---, a name: line and a description: line."}), 400
        folder = CONFIG_DIR / "skills" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(content, encoding="utf-8")
    return _skills_payload()


def _skills_payload():
    found = _byok_skills(_chosen_ws())
    return jsonify({"skills": [{"name": n, "description": s["description"], "path": str(s["path"]),
                                "global": str(s["path"]).startswith(str(CONFIG_DIR))} for n, s in found.items()]})


@app.route("/api/skills/<name>/delete", methods=["POST"])
def api_skill_delete(name):
    folder = CONFIG_DIR / "skills" / re.sub(r"[^a-z0-9_-]+", "-", name.lower())
    if not (folder / "SKILL.md").is_file():
        return jsonify({"error": "Only skills saved in Arena Desktop can be removed here."}), 404
    shutil.rmtree(folder)
    return _skills_payload()


@app.route("/api/onboarding", methods=["POST"])
def api_onboarding():
    try:
        providers.set_onboarding(str((request.get_json(silent=True) or {}).get("choice") or ""))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "onboarding": providers.onboarding()})


# ---------------------------------------------------------------- local OpenAI-compatible endpoint


def _arena_api_models():
    """Arena's Direct text models, when signed in and Arena mode is on (empty otherwise)."""
    try:
        if _own_mode() or not _signed_in_somewhere(get_client()):
            return []
        with app.test_client() as c:
            r = c.get("/api/models?mode=direct&modality=text", headers={"X-Arena-Token": _API_TOKEN})
        data = r.get_json(silent=True)
        items = data if isinstance(data, list) else (data or {}).get("models") or []
        return [m for m in items if isinstance(m, dict) and m.get("id") and m.get("name")]
    except Exception:  # noqa: BLE001
        return []


def _api_models_list():
    out = [{"id": f"{m['provider']}/{m['id']}", "owned_by": m.get("provider_name") or m["provider"]}
           for m in providers.catalog()]
    out += [{"id": f"arena/{m['name']}", "owned_by": "arena.ai"} for m in _arena_api_models()]
    return out


def _flatten_content(content) -> str:
    if isinstance(content, list):
        return "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return str(content or "")


def _api_chat(body: dict, session: str):
    """Backend of the local endpoint: yields provider-style (kind, value) events."""
    model = str(body.get("model") or "")
    messages = [m for m in body.get("messages") or [] if isinstance(m, dict)]
    if not model or not messages:
        raise providers.ProviderError("model and messages are required", 400)
    if model.startswith("arena/"):
        yield from _api_chat_arena(model[len("arena/"):], messages, session)
        return
    pid, _, mid = model.partition("/")
    prov = providers.get(pid)
    if prov is None or not mid:
        raise providers.ProviderError(f"Unknown model {model!r}. GET /v1/models lists the ids.", 404)
    yield from providers.stream_chat(prov, mid, messages, body.get("tools") or None)


def _api_session_key(model: str, messages: list, session: str) -> str:
    """Stable conversation key. An explicit header wins. Otherwise hash the model and
    the first user message, which OpenAI-style clients resend unchanged each turn."""
    if session:
        return session
    first = next((m for m in messages if m.get("role") == "user"), None)
    if first is None:
        return ""
    seed = json.dumps([model, _flatten_content(first.get("content"))], ensure_ascii=False)
    return "auto:" + hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _continues_chat(stored: dict, messages: list) -> bool:
    """True when the stored chat holds exactly the turns before the newest user message."""
    stored_turns = sum(1 for m in stored.get("messages") or [] if m.get("role") == "user")
    incoming_turns = sum(1 for m in messages if m.get("role") == "user")
    return incoming_turns >= 1 and stored_turns == incoming_turns - 1


def _api_chat_arena(name: str, messages: list, session: str):
    """Route an OpenAI-style request into a Direct chat on Arena through this app.

    With a session header the same Arena conversation is continued and only the
    newest user message is sent (Arena keeps the history); otherwise every
    request is a new chat that gets the whole transcript once."""
    if not _signed_in_somewhere(get_client()):
        raise providers.ProviderError("Arena Desktop is not signed in to arena.ai.", 401)
    match = next((m for m in _arena_api_models() if m["name"] == name), None)
    if match is None:
        raise providers.ProviderError(f"Arena has no Direct text model named {name!r}.", 404)
    key = _api_session_key(name, messages, session)
    chat_id = str(uuid.uuid5(uuid.NAMESPACE_URL, "arena-desktop-api:" + key)) if key else str(uuid.uuid4())
    stored = _load_chat(chat_id) or {}
    if stored.get("messages") and not _continues_chat(stored, messages):
        chat_id, stored = str(uuid.uuid4()), {}  # a different conversation reached the same key
    known = bool(stored.get("messages"))
    last_user = next((m for m in reversed(messages) if m.get("role") == "user"), {})
    if known:
        text = _flatten_content(last_user.get("content"))
    else:
        lines = [f"{m.get('role', 'user').capitalize()}: {_flatten_content(m.get('content'))}" for m in messages[:-1]]
        text = (("Conversation so far:\n" + "\n\n".join(lines) + "\n\nReply to this:\n") if lines else "") \
            + _flatten_content(messages[-1].get("content"))
    global _ui_mode, _ui_modality
    saved_mode = (_ui_mode, _ui_modality)  # an API call must not switch the window's mode
    with app.test_client() as c:
        resp = c.post("/api/chat", json={"message": text, "chat_id": chat_id, "mode": "direct",
                                          "modality": "text", "model_id": match["id"], "tools": False},
                      headers={"X-Arena-Token": _API_TOKEN}, buffered=False)
    _ui_mode, _ui_modality = saved_mode
    if resp.status_code >= 400:
        raise providers.ProviderError((resp.get_json(silent=True) or {}).get("error") or f"HTTP {resp.status_code}",
                                      resp.status_code)
    buf = ""
    for chunk in resp.response:
        buf += chunk.decode("utf-8", "replace") if isinstance(chunk, bytes) else chunk
        while "\n\n" in buf:
            block, buf = buf.split("\n\n", 1)
            if not block.startswith("data:"):
                continue
            try:
                ev = json.loads(block[5:].strip())
            except ValueError:
                continue
            if ev.get("type") == "text" and ev.get("model", "a") == "a":
                yield "text", ev.get("text") or ""
            elif ev.get("type") == "reasoning":
                yield "reasoning", ev.get("text") or ""
            elif ev.get("type") == "error":
                raise providers.ProviderError(ev.get("message") or "Arena error", 502)


OPENAI_SERVER = openai_server.OpenAIServer(models_fn=_api_models_list, chat_fn=_api_chat)


def _openai_server_status():
    cfg = providers.server_settings()
    return dict(cfg, running=OPENAI_SERVER.running, port=OPENAI_SERVER.port or cfg["port"],
                base_url=f"http://127.0.0.1:{OPENAI_SERVER.port or cfg['port']}/v1", error=OPENAI_SERVER.error)


@app.route("/api/openai-server", methods=["GET", "POST"])
def api_openai_server():
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        try:
            cfg = providers.save_server_settings(
                enabled=body.get("enabled") if isinstance(body.get("enabled"), bool) else None,
                port=body.get("port"), rotate_key=bool(body.get("rotate_key")))
        except (TypeError, ValueError) as e:
            return jsonify({"error": str(e)}), 400
        OPENAI_SERVER.stop()
        if cfg["enabled"]:
            OPENAI_SERVER.start(cfg["port"], cfg["key"])
    return jsonify(_openai_server_status())


def _openai_server_autostart():
    try:
        cfg = providers.server_settings() if providers.PROVIDERS_FILE.exists() else {}
        if cfg.get("enabled"):
            OPENAI_SERVER.start(cfg["port"], cfg["key"])
    except Exception:  # noqa: BLE001 - a busy port must not stop the app
        pass


_openai_server_autostart()


_MERGE_PROMPT = ("You combine two answers to the same request into one final answer. Keep what is correct and "
                 "specific from each, drop repetition, fix mistakes you can see, and keep the format the request "
                 "asks for. Write only the final answer, without mentioning that there were two answers.")


def _byok_display(uid: str) -> str:
    pid, model = providers.parse_uid(uid)
    prov = providers.get(pid) or {}
    return f"{model} · {prov.get('name') or pid}"


def _byok_battle_pair(existing: dict):
    """A started battle keeps its pair; a new one draws two different models
    from every enabled key that answered (or was not checked yet)."""
    if existing.get("model_a") and existing.get("model_b"):
        return existing["model_a"], existing["model_b"]
    import random
    pool = [m["uid"] for m in providers.catalog() if m.get("available") in (None, "", "ok", "unknown", "limited")]
    if len(set(pool)) < 2:
        return None, None
    a, b = random.sample(sorted(set(pool)), 2)
    return a, b


def _byok_multi(data: dict, chat_id: str, existing: dict, message: str, mode: str):
    """Battle, Side by Side and Merge with the user's own keys: two models
    stream at once into lanes A and B; Merge then writes one combined answer
    (lane M) with model A. No folder tools here: two agents editing the same
    files at once would step on each other."""
    import queue
    import threading
    if mode == "battle":
        uid_a, uid_b = _byok_battle_pair(existing)
        if not uid_a:
            return jsonify({"error": "Battle needs at least two models on your keys. Add another model or "
                                     "provider in Settings → AI providers.", "code": "unsupported_selection"}), 400
    else:
        uid_a = str(data.get("model_id") or existing.get("model_a") or "")
        uid_b = str(data.get("model_id_b") or existing.get("model_b") or "")
        if not (uid_a.startswith("byok:") and uid_b.startswith("byok:")):
            return jsonify({"error": "Pick two of your models.", "code": "unsupported_selection"}), 400
        if uid_a == uid_b:
            return jsonify({"error": "Pick two different models.", "code": "unsupported_selection"}), 400
    lanes = {}
    for key, uid in (("a", uid_a), ("b", uid_b)):
        try:
            pid, model = providers.parse_uid(uid)
        except ValueError as e:
            return jsonify({"error": str(e), "code": "bad_request"}), 400
        prov = providers.get(pid)
        if prov is None or not prov.get("enabled", True):
            return jsonify({"error": "One of the chosen providers was removed or turned off.",
                            "code": "unsupported_selection"}), 400
        lanes[key] = (prov, model, uid)
    real = {"a": _byok_display(uid_a), "b": _byok_display(uid_b)}
    shown = {"a": None, "b": None} if mode == "battle" else dict(real)
    history = list(existing.get("messages") or [])
    title = existing.get("title") or _smart_title(message)
    modality = str(data.get("modality") or existing.get("modality") or "text")
    _stop.clear()
    _chat_stop_event(chat_id).clear()

    def lane_history(key):
        # Each model sees its own earlier answers, not the other lane's.
        own = [dict(m, text=m.get("text_b") or "") if key == "b" and m.get("role") == "assistant" else m for m in history]
        convo = _byok_history(own, 120000)
        convo.append({"role": "user", "content": message})
        return convo

    def generate():
        _tl.error = None
        yield _sse({"type": "meta", "dual": True, "mode": mode, "modality": modality, "chat_id": chat_id,
                    "permission_mode": _perm_mode(), "names": {k: v for k, v in shown.items() if v}, "byok": True})
        stop_evt = getattr(_tl, "stop_event", None)
        should_stop = lambda: _stop.is_set() or bool(stop_evt and stop_evt.is_set())  # noqa: E731
        events = queue.Queue()

        def run(key, convo):
            prov, model, _uid = lanes[key]
            try:
                for kind, value in providers.stream_chat(prov, model, convo, None, should_stop):
                    events.put((key, kind, value))
            except providers.ProviderError as e:
                events.put((key, "error", str(e)))
            except Exception as e:  # noqa: BLE001 - one lane failing must not hang the other
                events.put((key, "error", f"{type(e).__name__}: {e}"))
            finally:
                events.put((key, "end", None))

        full = {"a": "", "b": ""}
        reasoning = {"a": "", "b": ""}
        errors = {}
        for key in ("a", "b"):
            threading.Thread(target=run, args=(key, lane_history(key)), daemon=True).start()
        open_lanes = 2
        while open_lanes:
            key, kind, value = events.get()
            if kind == "text":
                full[key] += value
                yield _sse({"type": "text", "model": key, "text": value})
            elif kind == "reasoning":
                reasoning[key] += value
                yield _sse({"type": "reasoning", "model": key, "text": value})
            elif kind == "error":
                errors[key] = value
                yield _sse({"type": "notice", "level": "warn", "text": f"Model {key.upper()}: {value}"})
            elif kind == "end":
                open_lanes -= 1
        merged = ""
        if mode == "merge" and full["a"].strip() and full["b"].strip() and not should_stop():
            prov, model, _uid = lanes["a"]
            ask = (f"Request:\n{message}\n\nAnswer 1:\n{full['a'].strip()}\n\nAnswer 2:\n{full['b'].strip()}")
            try:
                for kind, value in providers.stream_chat(prov, model, [{"role": "system", "content": _MERGE_PROMPT},
                                                                       {"role": "user", "content": ask}], None, should_stop):
                    if kind == "text":
                        merged += value
                        yield _sse({"type": "text", "model": "m", "text": value})
            except providers.ProviderError as e:
                yield _sse({"type": "notice", "level": "warn", "text": f"Merge failed: {e}"})
        history.append({"role": "user", "text": message})
        reply = {"role": "assistant", "text": full["a"].strip(), "text_b": full["b"].strip(), "names": shown}
        if mode == "battle":
            reply["hidden_names"] = real
        if merged.strip():
            reply["text_m"] = merged.strip()
        if reasoning["a"]:
            reply["reasoning"] = reasoning["a"]
        if reasoning["b"]:
            reply["reasoning_b"] = reasoning["b"]
        if errors:
            reply["lane_errors"] = {k: [v] for k, v in errors.items()}
        history.append(reply)
        _save_chat(chat_id, title=title, messages=history, mode=mode, modality=modality,
                   model_a=uid_a, model_b=uid_b, source="byok")
        yield _sse({"type": "done", "text_a": full["a"], "text_b": full["b"], "dual": True, "chat_id": chat_id,
                    "history_chars": _history_chars(history), "msg_index": len(history) - 1})

    return Response(stream_with_context(_sse_wrap(generate(), chat_id=chat_id, workspace_dir=None)),
                    mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _byok_vote(chat_id: str, chat: dict, value: str):
    """Own-key battles are judged on this computer: store the vote and reveal."""
    messages = [dict(m) if isinstance(m, dict) else m for m in (chat.get("messages") or [])]
    duals = [i for i, m in enumerate(messages) if isinstance(m, dict) and m.get("role") == "assistant" and "text_b" in m]
    if not duals:
        return jsonify({"error": "This chat has no paired answers to vote on.", "code": "bad_request"}), 422
    target = duals[-1]
    messages[target]["vote"] = value
    for i in duals:
        messages[i]["names"] = messages[i].get("hidden_names") or messages[i].get("names")
    _save_chat(chat_id, title=chat.get("title") or "Chat", messages=messages, mode=chat.get("mode"),
               modality=chat.get("modality"), model_a=chat.get("model_a"), model_b=chat.get("model_b"), source="byok")
    return jsonify({"ok": True, "local": True, "vote": value, "names": messages[target].get("names")})
