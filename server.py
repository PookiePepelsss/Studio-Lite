"""Studio Lite: a small MCP server that drives Roblox Studio with far fewer tokens.

It starts its own copy of Roblox's StudioMCP.exe, talks to it over stdio, and offers compact tools:
run, play, console, shot, test, check, changes, undo, sync, search, optimize, import_model, skill,
call and schema. Plain Python 3 standard library (Pillow optional, for smaller screenshots).
"""

import json
import os
import re
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import features  # noqa: E402
import history  # noqa: E402
from core import DEFAULT_CHARS, HERE, cap, run_luau, studio, text_of, text_result

SKILLS = os.path.join(HERE, "skills")
out_lock = threading.Lock()


def send_out(message):
    with out_lock:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


def tool_run(arguments):
    studio_id = arguments.get("studio_id")
    ok, text, edits = run_luau(arguments.get("code", ""), arguments.get("datamodel", "Edit"), studio_id, helpers=not arguments.get("raw"))
    note = ""
    if edits:
        try:
            history.record(edits, studio_id)
            note = f"\n[{len(edits)} edit(s) saved for undo]"
        except Exception as error:
            note = f"\n[edits applied, but saving them for undo failed: {error}]"
    return text_result(text + note, not ok, arguments.get("max_chars", DEFAULT_CHARS))


def tool_play(arguments):
    result = studio.call("start_stop_play", {"is_start": bool(arguments.get("start", True))}, arguments.get("studio_id"))
    return text_result(text_of(result)[:500], result.get("isError"))


def skill_list():
    rows = []
    for name in sorted(os.listdir(SKILLS)):
        doc = os.path.join(SKILLS, name, "SKILL.md")
        if not os.path.isfile(doc):
            continue
        match = re.search(r"^description:\s*(.+)$", open(doc, encoding="utf-8").read(), re.M)
        files = []
        for root, _, names in os.walk(os.path.join(SKILLS, name)):
            for file in names:
                relative = os.path.relpath(os.path.join(root, file), os.path.join(SKILLS, name)).replace("\\", "/")
                if relative != "SKILL.md":
                    files.append(relative)
        rows.append(f"## {name}\n{(match.group(1).strip() if match else '')[:300]}\nfiles: {', '.join(sorted(files))}")
    return "\n\n".join(rows)


def tool_skill(arguments):
    name = arguments.get("name")
    if not name:
        return text_result(skill_list(), limit=0)
    base = os.path.realpath(os.path.join(SKILLS, name))
    if not base.startswith(os.path.realpath(SKILLS) + os.sep) or not os.path.isdir(base):
        names = ", ".join(sorted(n for n in os.listdir(SKILLS) if os.path.isdir(os.path.join(SKILLS, n))))
        return text_result(f"unknown skill {name}. Skills: {names}", True)
    target = os.path.realpath(os.path.join(base, arguments.get("file") or "SKILL.md"))
    if not target.startswith(base + os.sep) or not os.path.isfile(target):
        return text_result(f"no file {arguments.get('file')} in {name}; skill with no name lists every file", True)
    text = open(target, encoding="utf-8").read()
    if os.path.basename(target) == "SKILL.md":
        text = re.sub(r"\A---\n.*?\n---\n+", "", text.replace("\r\n", "\n"), flags=re.S).replace("Base directory for this skill", "Skill folder")
        text += f"\n\n[studio-lite: read this skill's other files with skill(name=\"{name}\", file=\"references/<file>.md\") etc.]"
    return text_result(text, limit=arguments.get("max_chars", 30000))


def tool_call(arguments):
    name = arguments.get("name")
    if not name:
        return text_result("call needs name", True)
    args = dict(arguments.get("arguments") or {})
    explicit = args.pop("studio_id", None)
    result = studio.call(name, args, explicit)
    limit = arguments.get("max_chars", DEFAULT_CHARS)
    content = [{"type": "text", "text": cap(p.get("text", ""), limit)} if p.get("type") == "text" else p for p in result.get("content", [])]
    return {"content": content, "isError": bool(result.get("isError"))}


def tool_schema(arguments):
    tools = studio.tools()
    for tool in tools:
        if tool["name"] == arguments.get("name"):
            return text_result(json.dumps(tool.get("inputSchema", {}))[:4000])
    return text_result(f"unknown tool {arguments.get('name')}. Available: {', '.join(t['name'] for t in tools)}", True)


SID = {"type": "string", "description": "Only when several Studios are open."}
S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}
N = {"type": "number"}
A = {"type": "array", "items": {"type": "number"}}
SA = {"type": "array", "items": {"type": "string"}}


def tool(name, description, properties, required=()):
    properties = dict(properties)
    properties.setdefault("studio_id", SID)
    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = list(required)
    return {"name": name, "description": description, "inputSchema": schema}


TOOLS = [
    tool("run", (
        "Run Luau in Studio. Helpers: path(\"A.B.C\")->Instance; src(s); lines(s,first,last); grep(text,{lua=,root=,limit=,width=}); "
        "edit(s,{{old,new[,count]},...}) exact replace, count-checked, compile-checked, saved for undo; bounds(model[,relativeTo]); "
        "tree(inst,depth,limit); count(inst,class); hash(text); j(v)->JSON. Script args take an Instance or dotted path. Every returned value "
        "is shown; output capped at max_chars (6000)."
    ), {"code": S, "datamodel": {"type": "string", "enum": ["Edit", "Server", "Client"]}, "max_chars": I, "raw": B}, ["code"]),
    tool("play", "Start (start=true) or stop Play mode.", {"start": B}, ["start"]),
    tool("console", "Studio output new since the last read (all=true: whole log), repeats collapsed, stack filler dropped (keep_stack). filter, errors_only, last (80).",
         {"filter": S, "errors_only": B, "last": I, "all": B, "keep_stack": B}),
    tool("shot", "Viewport screenshot from camera [x,y,z] looking at target [x,y,z]; width px (800, 0=full); crop=[x0,y0,x1,y1] fractions for a close-up.",
         {"camera": A, "target": A, "width": I, "crop": A, "name": S}),
    tool("test", (
        "One-call play test: start Play, wait for the player, run `server` and `client` Luau (helpers included), wait `after` s, "
        "report new console lines (filter, errors_only, console_lines=40), stop Play (keep_playing=true to stay)."
    ), {"server": S, "client": S, "wait": N, "after": N, "filter": S, "errors_only": B, "console_lines": I, "keep_playing": B, "ready_timeout": N}),
    tool("check", (
        "Pre-publish check of scripts edited this session (or paths=[...], or root=\"ServerScriptService\"/\"game\"): compiles, --!strict, "
        "deprecated APIs, comments, GUI names vs the GUI allow list (from ~/.studio-lite/config.json)."
    ), {"paths": SA, "root": S}),
    tool("changes", "Scripts edited with edit(), newest last (all=true includes earlier sessions).", {"all": B, "last": I}),
    tool("undo", "Undo the last edit (steps=N for more, or id=prefix from changes). Refuses if later edits to that script would be lost unless force=true.",
         {"steps": I, "id": S, "force": B}),
    tool("sync", "Mirror the game's own scripts to ~/.studio-lite/sync/<place> (only changed ones are fetched).", {}),
    tool("search", "Search the mirrored scripts on this PC (syncs changed ones first; sync=false to skip). regex, case, within=path prefix, limit 60.",
         {"pattern": S, "regex": B, "case": B, "within": S, "limit": I, "width": I, "sync": B}, ["pattern"]),
    tool("optimize", (
        "Reduce a MeshPart's triangles while keeping its shape: target (default half), max_error (0.0015 of its size), dry_run. "
        "Uploads the new mesh and applies it to every part with the same mesh (same_mesh_everywhere=false: only this part)."
    ), {"part": S, "target": I, "max_error": N, "crease": N, "dry_run": B, "same_mesh_everywhere": B}, ["part"]),
    tool("import_model", (
        "Import an OBJ+MTL zip/folder as a block's new look: converts to GLB (one part per colour, exact MTL colours), uploads, "
        "fits it to the block's old visible size (fit=\"size\" all axes, or \"width\"), replaces the old visible meshes under Root, "
        "shadows off below shadow_below studs (1.5), solid=[part names] (default the biggest), yaw to turn it, copy=Workspace name."
    ), {"source": S, "block": S, "fit": S, "yaw": N, "shadow_below": N, "solid": SA, "copy": S, "name": S, "keep_old": B, "keep_glb": B}, ["source", "block"]),
    tool("skill", (
        "Roblox Luau skills on demand. No name: list. name: its SKILL.md. name+file: e.g. references/performance.md. Skills: "
        "roblox-luau-programming, -reviewer, -testing, -economy, -networking, -profiler, -migration, -crossserver. Load the matching one before that work."
    ), {"name": S, "file": S, "max_chars": I}),
    tool("call", "Any other StudioMCP tool by name (insert_asset, open_cloud_invoke, user_keyboard_input...); studio_id is filled in.",
         {"name": S, "arguments": {"type": "object"}, "max_chars": I}, ["name"]),
    tool("schema", "Input schema of one StudioMCP tool, for call.", {"name": S}, ["name"]),
]
for entry in TOOLS:
    if entry["name"] in ("skill", "schema"):
        entry["inputSchema"]["properties"].pop("studio_id", None)

HANDLERS = {
    "run": tool_run,
    "play": tool_play,
    "console": features.tool_console,
    "shot": features.tool_shot,
    "test": features.tool_test,
    "check": features.tool_check,
    "changes": history.tool_changes,
    "undo": history.tool_undo,
    "sync": features.tool_sync,
    "search": features.tool_search,
    "optimize": features.tool_optimize,
    "import_model": features.tool_import_model,
    "skill": tool_skill,
    "call": tool_call,
    "schema": tool_schema,
}


def handle(message):
    method = message.get("method")
    msg_id = message.get("id")
    if msg_id is None:
        return
    try:
        if method == "initialize":
            version = (message.get("params") or {}).get("protocolVersion", "2025-06-18")
            result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": {"name": "studio-lite", "version": "2.0.0"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = message.get("params") or {}
            handler = HANDLERS.get(params.get("name"))
            if not handler:
                raise ValueError(f"unknown tool {params.get('name')}")
            try:
                result = handler(params.get("arguments") or {})
            except Exception as error:
                result = text_result(f"studio-lite: {error}", True)
        elif method == "ping":
            result = {}
        else:
            send_out({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"unknown method {method}"}})
            return
        send_out({"jsonrpc": "2.0", "id": msg_id, "result": result})
    except Exception as error:
        send_out({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(error)}})


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            continue
        threading.Thread(target=handle, args=(message,), daemon=True).start()


if __name__ == "__main__":
    main()
