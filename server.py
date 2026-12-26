"""Studio Lite: a small MCP server that drives Roblox Studio with far fewer tokens.

It starts its own copy of Roblox's StudioMCP.exe, talks to it over stdio, and offers compact tools:
run, read, play, test, console, shot, press, compare, check, search, skill, steps, profile, call
(rarer tools: undo, save, upload, optimize, ...) and schema. Plain Python 3 standard library (Pillow optional, for smaller screenshots).
"""

import json
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import extras  # noqa: E402
import itemtest  # noqa: E402
import jobs  # noqa: E402
import models  # noqa: E402
import features  # noqa: E402
import history  # noqa: E402
import play  # noqa: E402
import quality  # noqa: E402
import reader  # noqa: E402
from core import DATA, DEFAULT_CHARS, HERE, cap, run_luau, studio, text_of, text_result, utf8

SKILLS = os.path.join(HERE, "skills")
out_lock = threading.Lock()


def send_out(message):
    with out_lock:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


LIBRARY = os.path.join(DATA, "lib")
answers = {}


def library_file(name):
    if not re.fullmatch(r"[\w-]{1,40}", name or ""):
        raise RuntimeError("helper names use letters, digits, _ and -")
    return os.path.join(LIBRARY, name + ".luau")


def save_helper(path, code):
    os.makedirs(LIBRARY, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(code)


def tool_run(arguments):
    studio_id = arguments.get("studio_id")
    code = arguments.get("code", "")
    lead = []
    for name in arguments.get("use") or []:
        path = library_file(name)
        if not os.path.isfile(path):
            saved = sorted(f[:-5] for f in os.listdir(LIBRARY)) if os.path.isdir(LIBRARY) else []
            return text_result(f"no saved helper {name}; saved: {', '.join(saved) or 'none'}", True)
        with open(path, encoding="utf-8") as handle:
            lead.append(handle.read())
    keep = library_file(arguments["save_as"]) if arguments.get("save_as") else None
    if arguments.get("live"):
        ok, text = extras.run_live("\n".join(lead + [code]), arguments.get("datamodel", "Server"), studio.pick(studio_id), arguments.get("timeout", 30))
        if keep and ok:
            save_helper(keep, code)
        return text_result(text, not ok, arguments.get("max_chars", DEFAULT_CHARS))
    saving = code
    if keep:
        code += "\nreturn 'saved'"
    ok, text, edits = run_luau(code, arguments.get("datamodel", "Edit"), studio_id, helpers=not arguments.get("raw"), lead="\n".join(lead))
    if keep and not ok:
        return text_result("not saved: " + text, True)
    if keep:
        save_helper(keep, saving)
    note = ""
    if edits:
        try:
            before = history.record(edits, studio_id)
            note = f"\n[{len(edits)} edit(s) saved for undo]"
        except Exception as error:
            before = {}
            note = f"\n[edits applied, but saving them for undo failed: {error}]"
        try:
            note += quality.report(before, studio_id)
        except Exception as error:
            note += f"\n[quality check failed: {str(error)[:200]}]"
    key = (code, tuple(lead), arguments.get("datamodel", "Edit"))
    if ok and not edits and len(text) > 600:
        if answers.get(key) == hash(text) and not arguments.get("full"):
            return text_result(f"(same answer as the last time this ran, {len(text)} chars; full=true shows it)")
        answers[key] = hash(text)
        while len(answers) > 200:
            answers.pop(next(iter(answers)))
    return text_result(text + note, not ok, arguments.get("max_chars", DEFAULT_CHARS))


def tool_steps(arguments):
    """Runs several tools in order in one call and stops at the first one that fails."""
    content, steps, playing = [], arguments.get("steps") or [], False
    for number, step in enumerate(steps, start=1):
        step = dict(step)
        name = step.pop("tool", None)
        if name == "wait":
            time.sleep(min(float(step.get("seconds", 1)), 30))
            continue
        handler = HANDLERS.get(name)
        if not handler or name == "steps":
            return {"content": content + [{"type": "text", "text": f"{number} unknown tool {name}"}], "isError": True}
        try:
            result = handler(step)
        except Exception as error:
            result = text_result(f"studio-lite: {error}", True)
        if name == "play" and not result.get("isError"):
            playing = step.get("start", True)
        text = text_of(result)
        if text and not (step.get("quiet") and not result.get("isError")):
            content.append({"type": "text", "text": f"{number} {name}{' ERROR' if result.get('isError') else ''}: {text}"})
        content.extend(part for part in result.get("content", []) if part.get("type") == "image")
        if result.get("isError") and not step.get("go_on"):
            left = len(steps) - number
            if left:
                content.append({"type": "text", "text": f"stopped, {left} step(s) not run"})
            if playing and any(later.get("tool") == "play" and later.get("start") is False for later in steps[number:]):  # never the user's own Play
                content.append({"type": "text", "text": text_of(tool_play({"start": False}))})
            return {"content": content, "isError": True}
    return {"content": content or [{"type": "text", "text": "done"}], "isError": False}


def tool_play(arguments):
    studio_id = studio.pick(arguments.get("studio_id"))
    starting = arguments.get("start", True)
    if starting and play.mode(studio_id) != "Edit":
        return text_result("Play is already running, maybe the user is testing.", True)
    problem = play.start(studio_id) if starting else play.stop(studio_id)
    return text_result(problem or ("Play started, player joined." if starting else "Play stopped."), bool(problem))


def tool_save(arguments):
    """Saves the open place like Ctrl+S. It never publishes."""
    studio_id = studio.pick(arguments.get("studio_id"))
    if play.mode(studio_id) != "Edit" or play.still_stopping():
        return text_result("not saved: Play is running or still closing", True)
    result = studio.call("save_place", {"notes": arguments["notes"]} if arguments.get("notes") else {}, studio_id)
    text = text_of(result)
    return text_result(text[:600], result.get("isError") or not re.search(r"\b(Saved|NotNeeded)\b", text))


def skill_list():
    rows = []
    for name in sorted(os.listdir(SKILLS)):
        doc = os.path.join(SKILLS, name, "SKILL.md")
        if not os.path.isfile(doc):
            continue
        with open(doc, encoding="utf-8") as handle:
            match = re.search(r"^description:\s*(.+)$", handle.read(), re.M)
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
    with open(target, encoding="utf-8") as handle:
        text = handle.read()
    if os.path.basename(target) == "SKILL.md":
        text = re.sub(r"\A---\n.*?\n---\n+", "", text.replace("\r\n", "\n"), flags=re.S).replace("Base directory for this skill", "Skill folder")
        text += f"\n\n[studio-lite: read this skill's other files with skill(name=\"{name}\", file=\"references/<file>.md\") etc.]"
    return text_result(text, limit=arguments.get("max_chars", 30000))


def tool_call(arguments):
    name = arguments.get("name")
    if not name:
        return text_result("call needs name", True)
    args = dict(arguments.get("arguments") or {})
    if name in HANDLERS and name != "call":
        return HANDLERS[name](args)
    explicit = args.pop("studio_id", None)
    result = studio.call(name, args, explicit)
    limit = arguments.get("max_chars", DEFAULT_CHARS)
    content = [{"type": "text", "text": cap(p.get("text", ""), limit)} if p.get("type") == "text" else p for p in result.get("content", [])]
    return {"content": content, "isError": bool(result.get("isError"))}


def tool_schema(arguments):
    for entry in RARE + TOOLS:
        if entry["name"] == arguments.get("name"):
            return text_result(entry["description"] + "\n" + json.dumps(entry["inputSchema"], separators=(",", ":")))
    tools = studio.tools()
    for tool in tools:
        if tool["name"] == arguments.get("name"):
            return text_result(json.dumps(tool.get("inputSchema", {}))[:4000])
    return text_result(f"unknown tool {arguments.get('name')}. Available: {', '.join(t['name'] for t in tools)}", True)


SID = {"type": "string", "description": "Only when several Studios are open; every tool then stays on it."}
SCRIPTS = ("code", "server", "client")
sent = {}


def patched(arguments, fix):
    """The arguments with every [old, new] pair applied, or which pair does not fit and how often its text was found."""
    arguments = dict(arguments)
    for number, (old, new) in enumerate(fix, start=1):
        found = {key: arguments[key].count(old) for key in SCRIPTS if isinstance(arguments.get(key), str)}
        if sum(found.values()) != 1:
            return None, (number, sum(found.values()))
        key = next(key for key, times in found.items() if times)
        arguments[key] = arguments[key].replace(old, new)
    return arguments, None


def refit(name, arguments):
    """Turns fix=[[old, new], ...] into the script sent before with only those texts changed; other arguments stay unless given again."""
    fix, rest = arguments.get("fix"), {key: value for key, value in arguments.items() if key != "fix"}
    if fix is None:
        return rest
    if not isinstance(fix, list) or not fix or not all(isinstance(pair, list) and len(pair) == 2 and all(isinstance(text, str) for text in pair) and pair[0] for pair in fix):
        raise RuntimeError('fix takes pairs: [["old text","new text"],...]')
    if any(rest.get(key) for key in SCRIPTS):
        raise RuntimeError("send the whole script or fix, not both")
    if not sent.get(name):
        raise RuntimeError(f"no {name} script was sent before in this chat; send the whole script")
    best = (0, 0)
    for earlier in reversed(sent[name]):
        ready, miss = patched({**earlier, **rest}, fix)
        if ready:
            return ready
        best = max(best, miss)
    number, times = best
    raise RuntimeError(f"fix {number}: {fix[number - 1][0][:80]!r} " + (f"is there {times} times, add text around it" if times else "is not in the last scripts") + ". Nothing ran.")


def fixable(name, handler):
    def handle(arguments):
        arguments = refit(name, arguments)
        if not any(arguments.get(key) for key in SCRIPTS) and name == "run":
            return text_result("run needs code, or fix to change the last script", True)
        if any(arguments.get(key) for key in SCRIPTS):
            sent[name] = sent.get(name, [])[-9:] + [arguments]
        return handler(arguments)

    return handle


S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}
N = {"type": "number"}
A = {"type": "array", "items": {"type": "number"}}
SA = {"type": "array", "items": {"type": "string"}}
PAIRS = {"type": "array", "items": {"type": "array"}}


def tool(name, description, properties, required=()):
    properties = dict(properties)
    properties.setdefault("studio_id", SID)
    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = list(required)
    return {"name": name, "description": description, "inputSchema": schema}


TOOLS = [
    tool("run", (
        "Run Luau in Studio; returned values are shown, long ones go to a file. Helpers: path(\"A.B\") src(s) lines(s,a,b) outline(s) body(s,fn) grep(text,{lua,root,limit}) "
        "edit(s,{{old,new},...}) (exact, checked, undoable) tree(i,depth) parts(i) bounds(m) count(i,class) each(root,class,fn) rec(name,fn) hash j RS SS SSS SP V3 f=string.format. s = Instance or path. "
        "fix=[[old,new],...] instead of code: the last script again with those texts changed. save_as/use: keep code by name. live=true (Play; Server or Client): runs inside the game, mod(path) = the game's own module; "
        "watch(path,fn) logs each call (arguments, results, time, caller), seen() reads it, unwatch(); me = the player."
    ), {"code": S, "live": B, "datamodel": {"type": "string", "enum": ["Edit", "Server", "Client"]}, "use": SA, "save_as": S, "full": B, "timeout": N, "max_chars": I, "fix": PAIRS}),
    tool("read", (
        "Parts of several scripts in one call. items: \"?word word\" (code about a topic, best first), \"Script\" (list of functions), \"Script.fn\", \"Script:120-180\", \"Script~text\" (lines with it). "
        "Script = name or path ending. Lines shown in the last 45 min are left out unless again=true."
    ), {"items": SA, "again": B, "max_chars": I}, ["items"]),
    tool("steps", "Several tools, in order: [{tool:\"run\",code:...},{tool:\"wait\",seconds:2},...]. Stops at an error unless go_on; quiet hides a step's text.",
         {"steps": {"type": "array", "items": {"type": "object"}}}, ["steps"]),
    tool("play", "Start or stop Play.", {"start": B}, ["start"]),
    tool("test", "Play test: start, run server/client Luau (mod, me as in run live), press, wait `after` s (until=Luau condition on the server instead of wait), shots (as shot views), new console lines, stop (keep_playing=true: stay). save=Name: throwaway save, deleted at the end. fix: as in run.",
         {"server": S, "client": S, "press": SA, "save": S, "wait": N, "until": S, "after": N, "shots": {"type": "array", "items": A}, "filter": S, "errors_only": B, "keep_playing": B, "take_over": B, "fix": PAIRS}),
    tool("console", "New output since the last read (all=true: all).", {"filter": S, "errors_only": B, "last": I, "all": B, "keep_stack": B}),
    tool("profile", "Slowest functions in Play, ms per second.", {"seconds": N, "side": {"type": "string", "enum": ["Server", "Client"]}, "filter": S, "top": I}),
    tool("press", "Mouse and keys in Play: do=[\"click 900 450\",\"click Buy\" (button by text or Name, \"Buy #2\"),\"down x y\",\"up x y\",\"right x y\",\"wait 0.7\",\"key E\",\"hold W 1.5\",\"type hi\"].", {"do": SA}, ["do"]),
    tool("shot", (
        "Picture of Studio. around=path: that object from 3 sides. views=[[cam xyz, target xyz],...] in one sheet (me=true: relative to the player). "
        "crop fractions. changed=true: only what changed. anim=id + times=[s]: that animation on the player (Play)."
    ), {"around": S, "views": {"type": "array", "items": A}, "me": B, "changed": B, "anim": S, "times": A, "width": I, "crop": A}),
    tool("compare", "Picture sheet of objects (paths; path@90 turns it). pairs=[[old,new]]: side by side, close-up of differences. angles: corner front back left right top below behind. same_size=false: real proportions.",
         {"items": SA, "pairs": {"type": "array", "items": SA}, "angles": SA, "same_size": B, "width": I, "file": S}),
    tool("search", "Search all scripts.", {"pattern": S, "regex": B, "case": B, "within": S, "limit": I}, ["pattern"]),
    tool("check", "Check scripts edited this session, or paths/root: compile, strict, old APIs, unknown names, GUI list.", {"paths": SA, "root": S}),
    tool("skill", "studio-lite: which call does which job, read first. Roblox Luau: programming, reviewer, testing, economy, networking, profiler, migration, crossserver (name=roblox-luau-...; file for a reference).",
         {"name": S, "file": S}),
    tool("call", "Rarer tools by name: item (place, sit, hold, break test), model (preview, upload, swap), save, undo, changes, uses, swap, push, sync, export, upload, optimize, import_model, stats, every StudioMCP tool. See schema first.",
         {"name": S, "arguments": {"type": "object"}, "max_chars": I}, ["name"]),
    tool("schema", "What a tool of call does and takes.", {"name": S}, ["name"]),
]
RARE = [
    tool("item", "Test items in one Play on a throwaway save: placed (front and behind), every seat sat on, held, broken with real mouse and back in the bag, new errors. One line per item, one picture sheet. do: only some of place sit hold break.",
         {"items": SA, "do": SA, "file": S, "wait": N, "break_limit": N}, ["items"]),
    tool("model", (
        "New models, by step. look: splits a pile of parts into objects G1.. (touching parts), lists parts, picture with a test colour per part. "
        "name: groups={G1:{name,parts:{\"Cube.01\":\"Blanket f0665e [Material]\"}}}. fit: scales to the old one's size (like=old, or a folder of olds by name; mode fit=same floor space, height, size, stretch, none). "
        "place: into=[block, tool] swaps the visible parts for the new ones, same spot and direction, held one welded; turn=degrees, dry_run. "
        "From a mesh file (json {Piece:{t:[[p,p,p]..],c:[hex per triangle]}}, studs), part=Piece: preview (file, target=old one: old next to new, nothing uploaded, picture=file.png), "
        "upload (file, name; the same mesh never twice), swap (file, into=[block, tool]: same bottom and middle, held one as long as before or held=studs; sink=y: the file's own position in the Root, y studs moved)."
    ), {"action": {"type": "string", "enum": ["look", "name", "fit", "place", "preview", "upload", "swap"]}, "target": S, "groups": {"type": "object"}, "like": S, "into": SA, "mode": S, "modes": {"type": "object"}, "turn": N, "dry_run": B, "force": B, "gap": N, "file": S, "part": S, "picture": S, "held": N, "sink": N, "angles": SA}, ["action"]),
    tool("save", "Save the open place, like Ctrl+S. Never publishes. Only when the user asked to save; each save is a new place version. notes=title for it.", {"notes": S}),
    tool("export", (
        "Write a model's meshes to file.obj+.mtl for Blender (pivot space, part colours). Lists triangles per piece, finds inside-out pieces and flips them (fix=false: leave)."
    ), {"target": S, "file": S, "fix": B}, ["target", "file"]),
    tool("upload", "Upload a file to the configured group or user and return its id: .glb/.fbx model (also mesh and texture ids), .wav/.mp3/.ogg sound, .png/.jpg image, .rbxm animation.", {"file": S, "name": S}, ["file"]),
    tool("uses", "Every object and script line that uses an asset id, plus who made it.", {"id": S}, ["id"]),
    tool("swap", "Replace an asset id everywhere (meshes, sounds, images, script text), undoable. Meshes stay on the same floor; keep=size (old size on every axis), height, or new.",
         {"old": S, "new": S, "keep": {"type": "string", "enum": ["size", "height", "new"]}, "dry_run": B}, ["old", "new"]),
    tool("push", (
        "Write edited scripts back: folder holds changed copies of files from the sync mirror (same names). Skips scripts changed in Studio meanwhile, "
        "compile-checked, saved for undo. create=true also makes new ModuleScripts from A.B.Name.luau."
    ), {"folder": S, "create": B}, ["folder"]),
    tool("changes", "Scripts edited with edit(), newest last (all=true includes earlier sessions).", {"all": B, "last": I}),
    tool("undo", "Undo the last edit (steps=N for more, or id=prefix from changes). Refuses if later edits to that script, or changes made by hand, would be lost unless force=true.",
         {"steps": I, "id": S, "force": B}),
    tool("sync", "Mirror the game's own scripts to ~/.studio-lite/sync/<place> (only changed ones are fetched).", {}),
    tool("optimize", (
        "Reduce a MeshPart's triangles while keeping its shape: target (default half), max_error (0.0015 of its size), dry_run. "
        "Uploads the new mesh and applies it to every part with the same mesh (same_mesh_everywhere=false: only this part)."
    ), {"part": S, "target": I, "max_error": N, "crease": N, "dry_run": B, "same_mesh_everywhere": B}, ["part"]),
    tool("import_model", (
        "Import an OBJ+MTL zip/folder as a block's new look: converts to GLB (one part per colour, exact MTL colours), uploads, "
        "fits it to the block's old visible size (fit=\"size\" all axes, or \"width\"), replaces the old visible meshes under Root, "
        "shadows off below shadow_below studs (1.5), solid=[part names] (default the biggest), yaw to turn it, copy=Workspace name."
    ), {"source": S, "block": S, "fit": S, "yaw": N, "shadow_below": N, "solid": SA, "copy": S, "name": S, "keep_old": B, "keep_glb": B}, ["source", "block"]),
    tool("stats", "Tokens each studio-lite tool used, biggest first (days=1).", {"days": I}),
]
for entry in TOOLS:
    if entry["name"] != "run":
        entry["inputSchema"]["properties"].pop("studio_id", None)

HANDLERS = {
    "run": fixable("run", tool_run),
    "read": reader.tool_read,
    "save": tool_save,
    "steps": tool_steps,
    "play": tool_play,
    "console": features.tool_console,
    "shot": extras.tool_shot,
    "export": extras.tool_export,
    "upload": jobs.tool_upload,
    "compare": jobs.tool_compare,
    "uses": jobs.tool_uses,
    "model": models.tool_model,
    "item": itemtest.tool_item,
    "swap": jobs.tool_swap,
    "push": extras.tool_push,
    "test": fixable("test", features.tool_test),
    "check": features.tool_check,
    "changes": history.tool_changes,
    "undo": history.tool_undo,
    "sync": features.tool_sync,
    "search": features.tool_search,
    "optimize": features.tool_optimize,
    "import_model": features.tool_import_model,
    "stats": extras.tool_stats,
    "press": extras.tool_press,
    "profile": extras.tool_profile,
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
            result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": {"name": "studio-lite", "version": "2.0.0"},
                      "instructions": "Before the first Studio call of a session, load skill(name=\"studio-lite\"): it maps each job to one ready call and saves tokens."}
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
            extras.note_usage(params.get("name"), params.get("arguments") or {}, result)
        elif method == "ping":
            result = {}
        else:
            send_out({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"unknown method {method}"}})
            return
        send_out({"jsonrpc": "2.0", "id": msg_id, "result": result})
    except Exception as error:
        send_out({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(error)}})


def main():
    utf8(sys.stdin, sys.stdout)
    reader.owner = f"{os.getpid()}|"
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
