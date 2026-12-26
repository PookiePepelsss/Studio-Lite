"""Connection to Roblox's StudioMCP.exe, running Luau in Studio, and shared helpers."""

import glob
import json
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.expanduser("~"), ".studio-lite")
PRELUDE = open(os.path.join(HERE, "prelude.luau"), encoding="utf-8").read()
DEFAULT_CHARS = 6000
CALL_TIMEOUT = 300
RECONNECT_WAIT = 30
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NOT_CONNECTED = re.compile(r"not connected|no roblox studio|studio_id|no studio|not found.*studio|disconnected", re.I)
SCRIPT_ERROR = re.compile(r"AssistantCommand|sabuiltin_|\[string \"")  # the caller's own code failed: never run it a second time
META_START = "<<SLMETA>>"
META_END = "<<SLEND>>"
HEADER = "local __slPack = table.pack(xpcall(function()"
FOOTER = (
    "end, function(e) return tostring(e) end))\n"
    "local __slOut = {}\n"
    "if __slPack[1] then for __i = 2, __slPack.n do __slOut[#__slOut + 1] = __slShow(__slPack[__i]) end end\n"
    f"return \"{META_START}\" .. j({{ ok = __slPack[1], err = (not __slPack[1]) and hint(tostring(__slPack[2])) or nil, edits = __slEdits, source = __slSource }}) .. \"{META_END}\" .. table.concat(__slOut, \"\\n\")"
)
PREFIX = PRELUDE + "\n" + HEADER + "\n"
OFFSET = PREFIX.count("\n")


def log(text):
    sys.stderr.write(f"[studio-lite] {text}\n")
    sys.stderr.flush()


def config():
    """~/.studio-lite/config.json, created with defaults on first use."""
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, "config.json")
    defaults = {
        "group_id": None,
        "user_id": None,
        "places": None,
        "gui_allowlist": None,
        "require_strict": True,
        "no_comments": False,
        "test_save": None,
    }
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(defaults, handle, indent=2)
        return defaults
    with open(path, encoding="utf-8-sig") as handle:  # Notepad and PowerShell put a mark at the start
        try:
            loaded = json.load(handle)
        except ValueError as error:
            raise RuntimeError(f"{path} is not valid JSON: {error}") from None
    return {**defaults, **loaded}


def write_json(path, data):
    """Replaces the file in one go, so nobody ever reads half of it, also when this program is killed."""
    temp = f"{path}.{os.getpid()}-{threading.get_ident()}.tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    for wait in (0.02, 0.05, 0.1, 0.2, 0.5, None):
        try:
            return os.replace(temp, path)
        except PermissionError:  # Windows: someone is reading it right now
            if wait is None:
                os.remove(temp)
                raise
            time.sleep(wait)


def utf8(*streams):
    """Windows reads and writes pipes in its old code page, which garbles or breaks on letters like é and emoji."""
    for stream in streams:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def find_studio_mcp():
    override = os.environ.get("STUDIO_MCP_EXE")
    if override and os.path.exists(override):
        return override
    if sys.platform == "darwin":
        found = [p for p in ("/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP", os.path.expanduser("~/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP")) if os.path.exists(p)]
    else:
        found = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "Versions", "*", "StudioMCP.exe"))
    if not found:
        raise RuntimeError("StudioMCP not found; install Roblox Studio or set STUDIO_MCP_EXE to its path")
    return max(found, key=os.path.getmtime)


def text_of(result):
    return "\n".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text")


def text_result(text, error=False, limit=DEFAULT_CHARS):
    return {"content": [{"type": "text", "text": cap(text, limit)}], "isError": bool(error)}


def cap(text, limit):
    if limit is None or limit <= 0 or len(text) <= limit:
        return text
    head = text[: int(limit * 0.8)]
    tail = text[-int(limit * 0.2):]
    return f"{head}\n... [{len(text) - len(head) - len(tail)} chars cut; all of it: {spill(text)}] ...\n{tail}"


def spill(text):
    """Saves a long answer to a file, so the rest can be read or searched there without running anything again."""
    folder = os.path.join(DATA, "out")
    os.makedirs(folder, exist_ok=True)
    for old in sorted(glob.glob(os.path.join(folder, "*.txt")), key=os.path.getmtime)[:-40]:
        try:
            os.remove(old)
        except OSError:
            pass
    path = os.path.join(folder, time.strftime("%H%M%S") + f"-{time.time_ns() // 1000000 % 1000:03d}.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


HIT = re.compile(r"^((?:[\w ()\[\]~-]+\.)+[\w ()\[\]~-]+):(\d+) (.*)$")


def fold_paths(text):
    """Script hits (path:line text) in a row from one script share a single path line."""
    out, group, current = [], [], None

    def flush():
        if len(group) > 1:
            out.append(current)
            out.extend(f" {number} {line}" for number, line in group)
        elif group:
            out.append(f"{current}:{group[0][0]} {group[0][1]}")
        group.clear()

    for line in text.split("\n"):
        match = HIT.match(line)
        if match and match.group(1) != current:
            flush()
            current = match.group(1)
        if match:
            group.append(match.group(2, 3))
        else:
            flush()
            current = None
            out.append(line)
    flush()
    return "\n".join(out)


def clean(text):
    return re.sub(r"(?:sabuiltin_\S*?:\d+: )+", "", text)


def renumber(text, lead=0):
    """Turns line numbers inside the wrapped chunk back into the caller's own line numbers."""
    def shift(match):
        number = int(next(g for g in match.groups() if g)) - OFFSET - lead
        return f"line {number}" if number > 0 else "helper"

    return re.sub(r"Script 'AssistantCommand', Line (\d+)|AssistantCommand:(\d+)|\[string \"[^\"]*\"\]:(\d+)", shift, text)


NOISE = re.compile(r"(?<![\w.-])(?:-?\d+\.\d{5,}(?:[eE][-+]?\d+)?|-?\d+(?:\.\d+)?e-\d+)(?![\w.-])")  # not inside ids like ab-48e-9300-cd


def short_number(match):
    """0.26087695360183716 -> 0.261; float noise costs tokens and says nothing. Script text is never touched."""
    value = float(match.group())
    if abs(value) < 1e-6:
        return "0"
    if abs(value) < 0.01:
        return f"{value:.3g}"
    return f"{round(value, 3):g}" if abs(value) < 1000 else f"{value:.2f}"


def collapse_runs(text):
    out = []
    for line in text.split("\n"):
        if out and out[-1][0] == line:
            out[-1][1] += 1
        else:
            out.append([line, 1])
    return "\n".join(line if n == 1 else f"{line}  (x{n})" for line, n in out)


def long_string(text):
    """A Luau long string holding exactly this text."""
    level = 0
    while f"]{'=' * level}]" in text + "]":
        level += 1
    return f"[{'=' * level}[\n{text}]{'=' * level}]"


def known_studio(listing):
    """With several Studios open: the only one whose place has been synced here before (or is in config "places")."""
    try:
        rows = json.loads(listing[listing.index("{") : listing.rindex("}") + 1])["studios"]
    except (ValueError, KeyError):
        return None
    places = {str(p) for p in config().get("places") or []}
    folder = os.path.join(DATA, "sync")
    if not places and os.path.isdir(folder):
        places = {name.rsplit("_", 1)[-1] for name in os.listdir(folder)}
    matches = [row["id"] for row in rows if row.get("placeId") and str(row["placeId"]) in places]
    return matches[0] if len(matches) == 1 else None


class Studio:
    """Client side of one StudioMCP.exe child process, with reconnects."""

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
            reply = self._request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "studio-lite", "version": "2.0"}}, 60)
            if "error" in reply:
                self.proc.kill()  # or the next call would take it for a working one
                raise RuntimeError(f"StudioMCP initialize failed: {reply['error']}")
            self._notify("notifications/initialized")
            if not os.environ.get("STUDIO_LITE_QUIET"):
                log(f"started {exe}")

    def _read(self, proc):
        for line in proc.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if not isinstance(message, dict) or "method" in message:
                continue
            waiter = self.pending.get(message.get("id"))
            if waiter:
                waiter["reply"] = message
                waiter["event"].set()
        for waiter in list(self.pending.values()):  # it closed: nobody will answer these any more
            if waiter["proc"] is proc and not waiter["event"].is_set():
                waiter["reply"] = {"error": {"message": "StudioMCP closed during the call; it may have run already, look before repeating it"}}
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
            waiter = {"event": threading.Event(), "reply": None, "proc": self.proc}
            self.pending[msg_id] = waiter
            try:
                self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params}) + "\n")
                self.proc.stdin.flush()
            except OSError as error:
                self.pending.pop(msg_id, None)
                return {"error": {"message": f"StudioMCP pipe closed: {error}"}, "unsent": True}
        try:
            if not waiter["event"].wait(timeout):
                return {"error": {"message": f"StudioMCP did not answer {method} within {timeout}s"}}
            return waiter["reply"]
        finally:
            self.pending.pop(msg_id, None)

    def raw_call(self, name, arguments, timeout=CALL_TIMEOUT):
        self.start()
        reply = self._request("tools/call", {"name": name, "arguments": arguments}, timeout)
        if "error" in reply:
            if reply.get("unsent"):
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(5)
                self.start()
                reply = self._request("tools/call", {"name": name, "arguments": arguments}, timeout)
            if "error" in reply:
                return {"content": [{"type": "text", "text": f"StudioMCP error: {reply['error'].get('message')}"}], "isError": True}
        return reply.get("result", {"content": [], "isError": True})

    def tools(self):
        self.start()
        return self._request("tools/list", {}, 60).get("result", {}).get("tools", [])

    def list_ids(self):
        listing = text_of(self.raw_call("list_roblox_studios", {}))
        return list(dict.fromkeys(UUID.findall(listing))), listing

    def pick(self, wanted=None, refresh=False):
        if wanted:
            self.studio_id = wanted
            return wanted
        if self.studio_id and not refresh:
            return self.studio_id
        deadline = time.time() + RECONNECT_WAIT
        while True:
            ids, listing = self.list_ids()
            if self.studio_id in ids:
                return self.studio_id
            if len(ids) == 1:
                self.studio_id = ids[0]
                return ids[0]
            if len(ids) > 1:
                known = known_studio(listing)
                if known:
                    self.studio_id = known
                    return known
                raise RuntimeError("Several Studios are open; pass studio_id. Listing:\n" + listing[:1500])
            if time.time() > deadline:
                raise RuntimeError("No Roblox Studio connected after 30 s. Open Studio and check its MCP setting is on.\n" + listing[:300])
            time.sleep(2)

    def call(self, name, arguments, studio_id=None, timeout=CALL_TIMEOUT):
        """Calls a StudioMCP tool for the chosen Studio, finding it again if Studio reconnected."""
        explicit = studio_id
        args = dict(arguments)
        if name != "list_roblox_studios":
            args["studio_id"] = self.pick(explicit)
        result = self.raw_call(name, args, timeout)
        lost = result.get("isError") and NOT_CONNECTED.search(text_of(result)) and not SCRIPT_ERROR.search(text_of(result))
        if lost and not explicit and name != "list_roblox_studios":
            args["studio_id"] = self.pick(refresh=True)
            result = self.raw_call(name, args, timeout)
        return result


studio = Studio()


def run_luau(code, datamodel="Edit", studio_id=None, helpers=True, exact=False, lead=""):
    """Runs Luau; returns (ok, text, edits). With helpers, every returned value is reported and edit() calls are collected.
    exact=True returns the body untouched (no folding or renumbering), for data rather than people. lead is code placed before it."""
    if lead:
        lead = lead.rstrip("\n") + "\n"
        code, skip = lead + code, lead.count("\n")
    else:
        skip = 0
    if not helpers:
        result = studio.call("execute_luau", {"code": code, "datamodel_type": datamodel}, studio_id)
        return not result.get("isError"), clean(text_of(result)), []
    full = PREFIX + code + "\n" + FOOTER
    result = studio.call("execute_luau", {"code": full, "datamodel_type": datamodel}, studio_id)
    text = clean(text_of(result))
    start, end = text.find(META_START), text.find(META_END)
    if start == -1 or end == -1:
        return False, collapse_runs(renumber(text, skip)), []
    try:
        meta = json.loads(text[start + len(META_START) : end])
    except ValueError:
        meta = {"ok": False, "err": "could not read the result"}
    body = text[end + len(META_END) :]
    edits = meta.get("edits") or []
    if not meta.get("ok"):
        return False, collapse_runs(renumber(meta.get("err") or "error", skip)), edits
    if exact:
        return True, body, edits
    body = body if meta.get("source") else NOISE.sub(short_number, body)
    return True, fold_paths(collapse_runs(renumber(body, skip))), edits


def run_json(code, studio_id=None, datamodel="Edit"):
    """Runs helper Luau whose result is j(value) and decodes it exactly."""
    ok, text, _ = run_luau(code, datamodel=datamodel, studio_id=studio_id, exact=True)
    if not ok:
        raise RuntimeError(text[:500])
    return json.loads(text)


def place_key(studio_id=None):
    ok, text, _ = run_luau('return game.Name .. "|" .. tostring(game.PlaceId)', studio_id=studio_id, helpers=False)
    name = text.strip() if ok and text.strip() else "unknown"
    key = re.sub(r"[^A-Za-z0-9 _.|()-]", "_", name).replace("|", "_")
    place_id = key.rsplit("_", 1)[-1]
    if place_id.isdigit() and place_id != "0":
        existing = []
        for area in ("sync", "undo"):
            folder = os.path.join(DATA, area)
            if os.path.isdir(folder):
                for entry in os.listdir(folder):
                    full = os.path.join(folder, entry)
                    if entry.endswith("_" + place_id) and os.path.isdir(full):
                        existing.append((os.path.getctime(full), entry))
        if existing:
            return min(existing)[1]
    return key


def fetch_string(expression, studio_id=None, chunk=30000, datamodel="Edit"):
    """Reads a long Luau string expression from Studio in chunks (no token cost: it stays in this process)."""
    parts = []
    first = 1
    while True:
        code = (
            f"local __v = ({expression}) if type(__v) ~= 'string' then return j(false) end "
            f"local __e = math.min(#__v, {first} + {chunk} - 1) "
            f"while __e < #__v and __e >= {first} do local __b = string.byte(__v, __e + 1) if __b < 0x80 or __b >= 0xC0 then break end __e -= 1 end "
            f"return j({{ s = __v:sub({first}, __e), n = __e + 1, done = __e >= #__v }})"
        )
        piece = run_json(code, studio_id, datamodel)
        if piece is False:
            return None
        parts.append(piece["s"])
        if piece["done"]:
            return "".join(parts)
        first = piece["n"]


def send_string(name, value, studio_id=None, chunk=40000):
    """Stores a long string in Studio's _G.__slBuffer[name] in chunks, for code that needs it."""
    ok, text, _ = run_luau(f"_G.__slBuffer = _G.__slBuffer or {{}} _G.__slBuffer[{json.dumps(name)}] = {{}} return 'ok'", studio_id=studio_id, helpers=False)
    if not ok:
        raise RuntimeError(text)
    for at in range(0, len(value), chunk):
        piece = value[at : at + chunk]
        ok, text, _ = run_luau(f"table.insert(_G.__slBuffer[{json.dumps(name)}], {long_string(piece)}) return 'ok'", studio_id=studio_id, helpers=False)
        if not ok:
            raise RuntimeError(text)
    return f"table.concat(_G.__slBuffer[{json.dumps(name)}])"
