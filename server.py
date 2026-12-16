"""studio-lite: a small MCP server that drives Roblox Studio with far fewer tokens.

It starts its own copy of Roblox's StudioMCP.exe and talks to it over stdio, then offers a
handful of compact tools instead of StudioMCP's 47:

  run      Luau in Studio with a helper library added in front (path, src, lines, grep, edit,
           bounds, tree, count, j), output capped unless asked for more.
  play     start or stop a Play session.
  console  Studio output with repeated lines collapsed and an optional filter.
  shot     a viewport screenshot from a camera position (passed through unchanged).
  call     any other StudioMCP tool by name, for the rare ones (uploads, inserts...).

Plain Python 3 standard library; stdio JSON-RPC, one message per line.
"""

import glob
import json
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PRELUDE = open(os.path.join(HERE, "prelude.luau"), encoding="utf-8").read()
DEFAULT_CHARS = 6000
CALL_TIMEOUT = 300
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

out_lock = threading.Lock()


def send_out(message):
    with out_lock:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


def log(text):
    sys.stderr.write(f"[studio-lite] {text}\n")
    sys.stderr.flush()


def find_studio_mcp():
    override = os.environ.get("STUDIO_MCP_EXE")
    if override and os.path.exists(override):
        return override
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "Versions")
    found = glob.glob(os.path.join(root, "*", "StudioMCP.exe"))
    if not found:
        raise RuntimeError("StudioMCP.exe not found under %LOCALAPPDATA%\\Roblox\\Versions; set STUDIO_MCP_EXE")
    return max(found, key=os.path.getmtime)


class Studio:
    """Client side of one StudioMCP.exe child process."""

    def __init__(self):
        self.proc = None
        self.next_id = 0
        self.pending = {}
        self.lock = threading.Lock()
        self.start_lock = threading.Lock()
        self.studio_id = None

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        with self.start_lock:
            if self.alive():
                return
            exe = find_studio_mcp()
            self.proc = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
            reply = self._request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "studio-lite", "version": "1.0"}}, 60)
            if "error" in reply:
                raise RuntimeError(f"StudioMCP initialize failed: {reply['error']}")
            self._notify("notifications/initialized")
            log(f"started {exe}")

    def _read(self, proc):
        for line in proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            waiter = self.pending.get(message.get("id"))
            if waiter:
                waiter["reply"] = message
                waiter["event"].set()

    def _notify(self, method, params=None):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        with self.lock:
            self.proc.stdin.write(json.dumps(body) + "\n")
            self.proc.stdin.flush()

    def _request(self, method, params, timeout):
        with self.lock:
            self.next_id += 1
            msg_id = self.next_id
            waiter = {"event": threading.Event(), "reply": None}
            self.pending[msg_id] = waiter
            self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params}) + "\n")
            self.proc.stdin.flush()
        try:
            if not waiter["event"].wait(timeout):
                return {"error": {"message": f"StudioMCP did not answer {method} within {timeout}s"}}
            return waiter["reply"]
        finally:
            self.pending.pop(msg_id, None)

    def call(self, name, arguments, timeout=CALL_TIMEOUT):
        self.start()
        reply = self._request("tools/call", {"name": name, "arguments": arguments}, timeout)
        if "error" in reply:
            return {"content": [{"type": "text", "text": f"StudioMCP error: {reply['error'].get('message')}"}], "isError": True}
        return reply.get("result", {"content": [], "isError": True})

    def tools(self):
        self.start()
        reply = self._request("tools/list", {}, 60)
        return reply.get("result", {}).get("tools", [])

    def pick_studio(self, wanted=None, refresh=False):
        if wanted:
            self.studio_id = wanted
            return wanted
        if self.studio_id and not refresh:
            return self.studio_id
        listing = text_of(self.call("list_roblox_studios", {}))
        ids = list(dict.fromkeys(UUID.findall(listing)))
        if len(ids) == 1:
            self.studio_id = ids[0]
            return ids[0]
        if not ids:
            raise RuntimeError("No Roblox Studio is connected. Open Studio with the MCP plugin enabled.\n" + listing[:500])
        raise RuntimeError("Several Studios are open; pass studio_id. Listing:\n" + listing[:1500])


studio = Studio()


def text_of(result):
    return "\n".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text")


def cap(text, limit):
    if limit is None or limit <= 0 or len(text) <= limit:
        return text
    head = text[: int(limit * 0.8)]
    tail = text[-int(limit * 0.2):]
    return f"{head}\n... [{len(text) - len(head) - len(tail)} chars cut; pass max_chars to see more] ...\n{tail}"


PRELUDE_LINES = PRELUDE.count("\n") + 1


def renumber(text):
    """Turns line numbers inside the prelude-wrapped chunk back into the caller's own line numbers."""
    def shift(match):
        return f"line {int(next(g for g in match.groups() if g)) - PRELUDE_LINES}"

    return re.sub(r"Script 'AssistantCommand', Line (\d+)|AssistantCommand:(\d+)|\[string \"[^\"]*\"\]:(\d+)", shift, text)


def collapse_runs(text):
    """Folds runs of identical consecutive lines into one line with a count."""
    out = []
    for line in text.split("\n"):
        if out and out[-1][0] == line:
            out[-1][1] += 1
        else:
            out.append([line, 1])
    return "\n".join(line if n == 1 else f"{line}  (x{n})" for line, n in out)


def with_studio(arguments, call):
    """Runs call(studio_id); if Studio reconnected under a new id, refreshes once and retries."""
    studio_id = studio.pick_studio(arguments.get("studio_id"))
    result = call(studio_id)
    text = text_of(result)
    if result.get("isError") and ("not connected" in text.lower() or "studio_id" in text.lower()) and not arguments.get("studio_id"):
        studio_id = studio.pick_studio(refresh=True)
        result = call(studio_id)
    return result


def tool_run(arguments):
    code = arguments.get("code", "")
    raw = bool(arguments.get("raw"))
    full = code if raw else PRELUDE + "\n" + code
    datamodel = arguments.get("datamodel", "Edit")
    result = with_studio(arguments, lambda sid: studio.call("execute_luau", {"code": full, "datamodel_type": datamodel, "studio_id": sid}))
    text = re.sub(r"(?:sabuiltin_\S*?:\d+: )+", "", text_of(result))
    if not raw:
        text = collapse_runs(renumber(text))
    return {"content": [{"type": "text", "text": cap(text, arguments.get("max_chars", DEFAULT_CHARS))}], "isError": bool(result.get("isError"))}


def tool_play(arguments):
    start = bool(arguments.get("start", True))
    result = with_studio(arguments, lambda sid: studio.call("start_stop_play", {"is_start": start, "studio_id": sid}))
    return {"content": [{"type": "text", "text": text_of(result)[:500]}], "isError": bool(result.get("isError"))}


console_seen = {}
STACK_NOISE = re.compile(r"^(Stack Begin|Stack End|Script '[^']*', Line \d+.*|line \d+)$")


def unseen(key, lines):
    """Lines after the ones returned last time for this Studio; all of them if the log was cleared."""
    previous = console_seen.get(key)
    console_seen[key] = lines
    if not previous:
        return lines, False
    if lines[: len(previous)] == previous:
        return lines[len(previous):], True
    tail = previous[-3:]
    for start in range(len(lines) - len(tail), -1, -1):
        if lines[start : start + len(tail)] == tail:
            return lines[start + len(tail):], True
    return lines, False


def tool_console(arguments):
    sid_box = {}

    def call(sid):
        sid_box["sid"] = sid
        return studio.call("get_console_output", {"studio_id": sid})

    result = with_studio(arguments, call)
    lines = renumber(re.sub(r"(?:sabuiltin_\S*?:\d+: )+", "", text_of(result))).splitlines()
    fresh, partial = unseen(sid_box.get("sid"), lines)
    if not arguments.get("all"):
        lines = fresh
    if not arguments.get("keep_stack"):
        lines = [line for line in lines if not STACK_NOISE.match(line.strip())]
    pattern = arguments.get("filter")
    if pattern:
        needle = pattern.lower()
        lines = [line for line in lines if needle in line.lower()]
    if arguments.get("errors_only"):
        lines = [line for line in lines if re.search(r"error|exception|failed|stack|warn", line, re.I)]
    counts = {}
    order = []
    for line in lines:
        if line not in counts:
            order.append(line)
            counts[line] = 0
        counts[line] += 1
    collapsed = [line if counts[line] == 1 else f"{line}  (x{counts[line]})" for line in order]
    last = int(arguments.get("last", 80))
    shown = collapsed[-last:]
    scope = "new since last read" if partial and not arguments.get("all") else "whole log"
    header = f"{len(lines)} lines ({scope}), {len(order)} distinct" + (f", showing last {len(shown)}" if len(shown) < len(collapsed) else "")
    return {"content": [{"type": "text", "text": header + "\n" + "\n".join(shown)}], "isError": bool(result.get("isError"))}


def shrink(part, width, crop=None):
    """Crops (fractions 0-1 of the image) and downscales a base64 image so it costs fewer tokens; returns the part unchanged if it can't."""
    try:
        import base64
        import io

        from PIL import Image

        image = Image.open(io.BytesIO(base64.b64decode(part["data"]))).convert("RGB")
        if crop and len(crop) == 4:
            x0, y0, x1, y1 = (min(max(float(v), 0.0), 1.0) for v in crop)
            if x1 > x0 and y1 > y0:
                image = image.crop((round(x0 * image.width), round(y0 * image.height), round(x1 * image.width), round(y1 * image.height)))
        if width <= 0 or image.width <= width:
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=82)
            return {"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(buffer.getvalue()).decode()}
        height = max(1, round(image.height * width / image.width))
        buffer = io.BytesIO()
        image.resize((width, height), Image.LANCZOS).save(buffer, "JPEG", quality=82)
        return {"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(buffer.getvalue()).decode()}
    except Exception as error:
        log(f"could not shrink screenshot: {error}")
        return part


def tool_shot(arguments):
    def call(sid):
        args = {"studio_id": sid, "capture_id": arguments.get("name", f"shot{int(time.time())}")}
        if "camera" in arguments:
            args["camera_position"] = arguments["camera"]
        if "target" in arguments:
            args["look_at_position"] = arguments["target"]
        return studio.call("screen_capture", args)

    result = with_studio(arguments, call)
    width = int(arguments.get("width", 800))
    crop = arguments.get("crop")
    if width > 0 or crop:
        result = dict(result)
        result["content"] = [shrink(part, width, crop) if part.get("type") == "image" else part for part in result.get("content", [])]
    return result


SKILLS = os.path.join(HERE, "skills")


def skill_list():
    rows = []
    for name in sorted(os.listdir(SKILLS)):
        doc = os.path.join(SKILLS, name, "SKILL.md")
        if not os.path.isfile(doc):
            continue
        text = open(doc, encoding="utf-8").read()
        match = re.search(r"^description:\s*(.+)$", text, re.M)
        description = match.group(1).strip() if match else ""
        files = []
        for root, _, names in os.walk(os.path.join(SKILLS, name)):
            for file in names:
                relative = os.path.relpath(os.path.join(root, file), os.path.join(SKILLS, name)).replace("\\", "/")
                if relative != "SKILL.md":
                    files.append(relative)
        rows.append(f"## {name}\n{description[:300]}\nfiles: {', '.join(sorted(files))}")
    return "\n\n".join(rows)


def tool_skill(arguments):
    name = arguments.get("name")
    if not name:
        return {"content": [{"type": "text", "text": skill_list()}], "isError": False}
    base = os.path.realpath(os.path.join(SKILLS, name))
    if not base.startswith(os.path.realpath(SKILLS) + os.sep) or not os.path.isdir(base):
        names = ", ".join(sorted(n for n in os.listdir(SKILLS) if os.path.isdir(os.path.join(SKILLS, n))))
        return {"content": [{"type": "text", "text": f"unknown skill {name}. Skills: {names}"}], "isError": True}
    target = os.path.realpath(os.path.join(base, arguments.get("file") or "SKILL.md"))
    if not target.startswith(base + os.sep) or not os.path.isfile(target):
        return {"content": [{"type": "text", "text": f"no file {arguments.get('file')} in {name}; call skill with only name to see its files listed in SKILL.md, or with no name for the full list"}], "isError": True}
    text = open(target, encoding="utf-8").read()
    if os.path.basename(target) == "SKILL.md":
        text = re.sub(r"\A---\n.*?\n---\n+", "", text.replace("\r\n", "\n"), flags=re.S)
        text = text.replace("Base directory for this skill", "Skill folder")
        text += f"\n\n[studio-lite: read this skill's other files with skill(name=\"{name}\", file=\"references/<file>.md\") etc.]"
    return {"content": [{"type": "text", "text": cap(text, arguments.get("max_chars", 30000))}], "isError": False}


def tool_call(arguments):
    name = arguments.get("name")
    args = dict(arguments.get("arguments") or {})
    if not name:
        return {"content": [{"type": "text", "text": "call needs name"}], "isError": True}
    if name != "list_roblox_studios" and "studio_id" not in args:
        args["studio_id"] = studio.pick_studio()
    result = studio.call(name, args)
    limit = arguments.get("max_chars", DEFAULT_CHARS)
    content = []
    for part in result.get("content", []):
        if part.get("type") == "text":
            content.append({"type": "text", "text": cap(part.get("text", ""), limit)})
        else:
            content.append(part)
    return {"content": content, "isError": bool(result.get("isError"))}


def tool_schema(arguments):
    name = arguments.get("name")
    for tool in studio.tools():
        if tool["name"] == name:
            return {"content": [{"type": "text", "text": json.dumps(tool.get("inputSchema", {}))[:4000]}], "isError": False}
    names = ", ".join(t["name"] for t in studio.tools())
    return {"content": [{"type": "text", "text": f"unknown tool {name}. Available: {names}"}], "isError": True}


STUDIO_ID = {"type": "string", "description": "Only when several Studios are open; otherwise the open one is used."}
TOOLS = [
    {
        "name": "run",
        "description": (
            "Run Luau in Roblox Studio. Helpers are predefined: path(\"ServerScriptService.X.Y\") -> Instance; "
            "src(script) -> source; lines(script, first, last) -> numbered lines; grep(text, {lua=bool, root=, limit=, width=}) -> "
            "\"path:line text\" across game scripts; edit(script, {{old, new[, count]}, ...}) -> exact replace with match-count check, "
            "compile check and UpdateSourceAsync; bounds(model[, relativeToPart]) -> visible size/min/max; tree(inst, depth, limit); "
            "count(inst, className); j(value) -> JSON. Script args accept an Instance or a dotted path. Return a string. "
            "Output is capped at max_chars (default 6000)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Luau; use `return` for the result."},
                "datamodel": {"type": "string", "enum": ["Edit", "Server", "Client"], "description": "Default Edit. Server/Client only during Play."},
                "max_chars": {"type": "integer", "description": "Output cap; 0 for no cap."},
                "raw": {"type": "boolean", "description": "Send without the helper library."},
                "studio_id": STUDIO_ID,
            },
            "required": ["code"],
        },
    },
    {
        "name": "play",
        "description": "Start (start=true) or stop (start=false) Play mode in Studio.",
        "inputSchema": {"type": "object", "properties": {"start": {"type": "boolean"}, "studio_id": STUDIO_ID}, "required": ["start"]},
    },
    {
        "name": "console",
        "description": "Studio output: only lines new since the last console read (all=true for the whole log), repeats collapsed (xN), stack-trace filler dropped (keep_stack=true to keep). Optional case-insensitive filter, errors_only, last N distinct lines (default 80).",
        "inputSchema": {"type": "object", "properties": {"filter": {"type": "string"}, "errors_only": {"type": "boolean"}, "last": {"type": "integer"}, "all": {"type": "boolean"}, "keep_stack": {"type": "boolean"}, "studio_id": STUDIO_ID}},
    },
    {
        "name": "shot",
        "description": "Screenshot of the Studio viewport, optionally from camera [x,y,z] looking at target [x,y,z]. Shrunk to `width` px (default 800, 0 = full size) to save tokens. crop=[x0,y0,x1,y1] (fractions 0-1) keeps only that area, a cheap close-up.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "camera": {"type": "array", "items": {"type": "number"}},
                "target": {"type": "array", "items": {"type": "number"}},
                "width": {"type": "integer"},
                "crop": {"type": "array", "items": {"type": "number"}},
                "name": {"type": "string"},
                "studio_id": STUDIO_ID,
            },
        },
    },
    {
        "name": "skill",
        "description": (
            "Roblox Luau skills (instructions, references, templates), loaded on demand. No name: list all with descriptions and files. "
            "name: that skill's SKILL.md. name + file: one of its files, e.g. file=\"references/performance.md\" or \"assets/TestKit.luau\". "
            "Skills: roblox-luau-programming (write code), roblox-luau-reviewer (read-only audit), roblox-luau-testing, roblox-luau-economy, "
            "roblox-luau-networking, roblox-luau-profiler, roblox-luau-migration, roblox-luau-crossserver. Load the matching skill before that kind of work."
        ),
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "file": {"type": "string"}, "max_chars": {"type": "integer"}}},
    },
    {
        "name": "call",
        "description": "Call any other Roblox StudioMCP tool by name (e.g. insert_asset, open_cloud_invoke, user_keyboard_input). studio_id is filled in. Use schema to see its arguments.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "arguments": {"type": "object"}, "max_chars": {"type": "integer"}},
            "required": ["name"],
        },
    },
    {
        "name": "schema",
        "description": "Input schema of one StudioMCP tool, for use with call.",
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
]
HANDLERS = {"run": tool_run, "play": tool_play, "console": tool_console, "shot": tool_shot, "call": tool_call, "schema": tool_schema, "skill": tool_skill}


def handle(message):
    method = message.get("method")
    msg_id = message.get("id")
    if msg_id is None:
        return
    try:
        if method == "initialize":
            version = (message.get("params") or {}).get("protocolVersion", "2025-06-18")
            result = {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": {"name": "studio-lite", "version": "1.0.0"}}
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
                result = {"content": [{"type": "text", "text": f"studio-lite: {error}"}], "isError": True}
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
