#!/usr/bin/env python3
"""Heuristic lead generator for roblox-luau-reviewer.

Usage: python3 scan_luau.py PATH [PATH ...]         (files or folders; .lua/.luau)
       python3 scan_luau.py --map PATH [PATH ...]   every remote and store, and who uses them
Scan the whole project at once: handlers are followed into the modules they live in.
Prints one lead per line:  file:line  ID  [severity]  message   (file:12,40 when it repeats in a file)
These are LEADS. Read the code before reporting anything; absence of a lead is not proof of safety.
"""
import re
import sys
from pathlib import Path

YIELD = re.compile(r"(?<![\w.:])wait\s*\(|task\.wait\s*\(|:Wait\s*\(\s*\)|WaitForChild\s*\(|Async\s*\(|:InvokeServer\s*\(|PromptPurchase")
MUTATE = re.compile(r"[-+]=|table\.(?:remove|insert)\s*\(|:Destroy\s*\(|\]\s*=[^=]")
HANDLER = re.compile(r"OnServerInvoke\s*=\s*function|OnServerEvent\s*:\s*Connect\s*\(\s*function|\.Triggered\s*:\s*Connect\s*\(\s*function|\.Touched\s*:\s*Connect\s*\(\s*function|ProcessReceipt\s*=\s*function|function\s+\w*(?:[Tt]rade|[Ss]wap|[Gg]ift|[Tt]ransfer|[Ss]ell|[Bb]uy|[Pp]urchase|[Cc]raft|[Rr]edeem|[Cc]laim|[Cc]ollect|[Pp]ickup)\w*\s*\(")
HOT = re.compile(r"(?:Heartbeat|RenderStepped|PreRender|PreSimulation|PostSimulation|Stepped)\s*:\s*Connect\s*\(|BindToRenderStep\s*\(")
ALLOC = [
    (re.compile(r"\bfunction\s*\("), "closure"),
    (re.compile(r"(?<![\w\]\)])\{"), "table constructor"),
    (re.compile(r"\.\."), "string concat"),
    (re.compile(r":GetPlayers\s*\(|:GetChildren\s*\(|:GetDescendants\s*\("), "array-returning call"),
    (re.compile(r"Instance\.new\s*\("), "Instance.new"),
    (re.compile(r":FindFirstChild\w*\s*\(|:WaitForChild\s*\("), "instance lookup"),
]
CLIENT_PARAM = re.compile(r"(?:OnServerEvent\s*:\s*(?:Connect|Once)\s*\(|OnServerInvoke\s*=)\s*function\s*\(\s*\w+\s*,[^)]*\b(damage|dmg|amount|price|cost|reward|coins?|money|userid|key|result|count|quantity)\b", re.I)
GRANT_NAMES = re.compile(r"\b(?:give|grant|award|addItem|addCoins|add)\w*\s*\(", re.I)
DEPRECATED = [
    (re.compile(r"(?<![\w.:])wait\s*\("), "Medium", "deprecated wait(): use task.wait()"),
    (re.compile(r"(?<![\w.:])spawn\s*\("), "Medium", "deprecated spawn(): use task.spawn()/task.defer()"),
    (re.compile(r"(?<![\w.:])delay\s*\("), "Medium", "deprecated delay(): use task.delay()"),
    (re.compile(r"(?<![\w.:])tick\s*\("), "Low", "deprecated tick(): use os.clock()/os.time()"),
    (re.compile(r"Instance\.new\(\s*[\"'][\w]+[\"']\s*,\s*[^)\s]"), "Low", "Instance.new(class, parent): set Parent last"),
    (re.compile(r"\bBody(?:Velocity|Position|Gyro|Force|Thrust|AngularVelocity)\b"), "Medium", "legacy body mover: use LinearVelocity/AlignPosition/AlignOrientation/VectorForce/AngularVelocity"),
    (re.compile(r"\.(?:RotVelocity|Velocity)\b"), "Low", "Velocity/RotVelocity: use AssemblyLinearVelocity/AssemblyAngularVelocity"),
    (re.compile(r"FindPartOnRay"), "Medium", "FindPartOnRay: use workspace:Raycast"),
    (re.compile(r"FindPartsInRegion3|\bRegion3\.new"), "Medium", "Region3 queries: use GetPartBoundsInBox/InRadius"),
    (re.compile(r"[Hh]umanoid\w*:LoadAnimation"), "Low", "Humanoid:LoadAnimation: use Animator:LoadAnimation"),
    (re.compile(r":GetMouse\s*\("), "Low", "GetMouse: use UserInputService/ContextActionService"),
    (re.compile(r":(?:connect|disconnect)\s*\("), "Low", "lowercase connect/disconnect: use Connect/Disconnect"),
    (re.compile(r":Remove\s*\(\s*\)"), "Low", "Instance:Remove(): use Destroy()"),
    (re.compile(r"game\.Workspace"), "Low", "game.Workspace: use workspace"),
    (re.compile(r"(?<![\w.])unpack\s*\(|table\.getn"), "Low", "unpack/table.getn: use table.unpack/#t"),
    (re.compile(r"\b(?:getfenv|setfenv)\b"), "Medium", "getfenv/setfenv: deoptimizes the module"),
    (re.compile(r"\bcollectgarbage\s*\("), "Low", "collectgarbage: use gcinfo()"),
    (re.compile(r"ContextActionService\s*:\s*BindAction"), "Low", "ContextActionService is being sunset: use the Input Action System"),
    (re.compile(r"ReserveServerAsync|ReservedServerAccessCode|ShouldReserveServer"), "Low", "deprecated reserved-server flow: use TeleportOptions.ReservedServerId"),
    (re.compile(r"TeleportPartyAsync"), "Low", "TeleportPartyAsync is deprecated: one TeleportAsync with all members"),
    (re.compile(r"SetPartCollisionGroup|CreateCollisionGroup"), "Low", "legacy collision group API: use part.CollisionGroup/RegisterCollisionGroup"),
]
CLAIM = re.compile(r"(?i)\b\w*(?:claim|collect|taken|used|debounce|busy|picked)\w*\s*(?:\[[^\]]*\])?\s*=\s*true|SetAttribute\(\s*[\"\'][\w]*(?:claim|collect|taken|used)[\w]*[\"\']\s*,\s*true")
SEV = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


REMOTE = r"(?:OnServerEvent\s*:\s*(?:Connect|Once)\s*\(|OnServerInvoke\s*=)"


def inline_named_handlers(joined: str) -> str:
    """Give `Event:Connect(onBuy)` the parameter list of onBuy, so named handlers are checked too."""
    signatures = dict(re.findall(r"function\s+([\w.:]+)\s*\(([^)]*)\)", joined))

    def expand(match):
        params = signatures.get(match.group(2))
        return match.group(0) if params is None else f"{match.group(1)} function({params.replace(chr(10), ' ')})"

    return re.sub(rf"({REMOTE})\s*([\w.:]+)(?=\s*(?:\)|$))", expand, joined, flags=re.M)


def named_handlers(joined: str) -> set:
    """Functions connected to an event or remote by name: their bodies are entry points."""
    return set(re.findall(rf"(?:{REMOTE}|\.(?:Touched|Triggered)\s*:\s*Connect\s*\(|ProcessReceipt\s*=)\s*([A-Za-z_]\w*)\s*(?:\)|$)", joined, re.M)) - {"function"}


def handlers_take_payload(joined: str) -> bool:
    """False when every remote handler is a visible function with at most the player parameter."""
    connects = re.findall(rf"{REMOTE}\s*(function\s*\(([^)]*)\))?", joined)
    if not connects:
        return False
    for whole, params in connects:
        if not whole:
            return True  # named handler: cannot see its parameters
        if len([p for p in params.split(",") if p.strip()]) > 1:
            return True
    return False


TOKEN = re.compile(
    r"--\[(=*)\[.*?(?:\]\1\]|\Z)"  # block comment
    r"|--[^\n]*"  # line comment
    r"|\[(=*)\[.*?(?:\]\2\]|\Z)"  # long string
    r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`",
    re.S,
)


def without_comments(source: str, keep_strings: bool = True) -> str:
    """Blank out comments (and, if asked, text in quotes), keeping line numbers."""
    def replace(match):
        text = match.group(0)
        if keep_strings and not text.startswith("--"):
            return text
        return re.sub(r"[^\n]", " ", text)

    return TOKEN.sub(replace, source)


def block_from(lines, start):
    """Return [(index, code)] of the function body opened on lines[start] (depth heuristic)."""
    depth, body = 0, []
    for j in range(start, len(lines)):
        code = re.sub(r"\"[^\"]*\"|'[^']*'", '""', lines[j])  # words like "end" inside text do not count
        before = lines[j - 1].rstrip() if j else ""
        opens = len(re.findall(r"\b(?:function|do|repeat)\b", code)) + len(re.findall(r"\bif\b", code))
        opens -= len(re.findall(r"(?:[=(,{+*/<>-]|\.\.|\b(?:return|and|or|not|in)\b)\s*if\b", code))  # a value, it has no end
        if re.match(r"\s*if\b", code) and re.search(r"(?:[=(,{]|\.\.|\b(?:return|and|or))$", before):
            opens -= 1
        closes = len(re.findall(r"\bend\b", code)) + len(re.findall(r"\buntil\b", code))
        depth += opens - closes
        if j > start:
            body.append((j, lines[j]))
        if depth <= 0 and j > start:
            break
    return body


# store:GetAsync(key) or pcall(store.GetAsync, store, key); the bare word in a list or an Enum is not a call.
STORE_CALL = re.compile(r"([\w.]+(?:\([^()]*\))?):(Get|Set|Update)Async\s*\(|\b([\w.]+)\.(Get|Set|Update)Async\s*,\s*\3\s*,")


def arguments_at(text: str, start: int) -> list:
    """[(start, end)] of each argument from start up to the bracket that closes the call."""
    depth, spans, begin = 0, [], start
    for k in range(start, len(text)):
        ch = text[k]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                spans.append((begin, k))
                break
            depth -= 1
        elif ch == "," and depth == 0:
            spans.append((begin, k))
            begin = k + 1
    return spans


def seconds(text: str, joined: str) -> float:
    """What a wait's argument is worth: a number, a name set to a number in this file, or 0 when unknown."""
    if re.fullmatch(r"\w+", text) and not text[0].isdigit():
        values = set(re.findall(rf"\b{text}\s*(?::\s*number\s*)?=\s*([\d.]+)\s*$", joined, re.M))
        text = values.pop() if len(values) == 1 else ""
    return float(text) if re.fullmatch(r"\d+(?:\.\d+)?", text) else 0.0


def store_calls(joined: str, unquoted: str) -> list:
    """(line, Get/Set/Update, key text, value text) of every real DataStore call, line counted from 0."""
    other = {"HttpService"}
    for left in re.findall(r"^([^\n=]*)=[^\n]*(?:GetSortedMap|GetHashMap|GetQueue|HttpService)", unquoted, re.M):
        other |= set(re.findall(r"\w+", left)) - {"local", "any"}
    for name, source in re.findall(r"(\w+)\s*(?::[^=\n]+)?=(?!=)([^(\n]*)$", unquoted, re.M):  # presenceMap = ok and result or nil
        if other & set(re.findall(r"\w+", source)):
            other.add(name)
    calls = []
    for m in STORE_CALL.finditer(unquoted):
        if (m.group(1) or m.group(3)).split(".")[-1] in other:
            continue
        spans = arguments_at(unquoted, m.end())
        key = re.sub(r"\s+", "", joined[spans[0][0] : spans[0][1]]) if spans else ""
        value = joined[spans[1][0] : spans[1][1]].strip() if len(spans) > 1 else ""
        calls.append((unquoted[: m.start()].count("\n"), m.group(2) or m.group(4), key, value))
    return calls


def may_be_same_key(a: str, b: str) -> bool:
    """Only different fixed text ("ban_" and "owner_") proves two keys differ; variable names prove nothing."""
    fixed = [["".join(m) for m in re.findall(r"\"([^\"]*)\"|'([^']*)'|`([^`{]*)[^`]*`", key)] for key in (a, b)]
    fixed = [[text for text in texts if text] for texts in fixed]
    return not (all(fixed) and fixed[0] != fixed[1])


NAMED = re.compile(r"function\s+(?:[\w.]+[.:])?(\w+)\s*\(|(\w+)\s*(?::[^=\n]+)?=\s*function")


def functions_of(code: list, start: int = 0, stop: int = None) -> list:
    """(first line, last line, name or None, its own lines) per function. A closure belongs to the function around it, a named
    function inside another one stands alone, so a module built inside one big function is not seen as a single step."""
    found, k, stop = [], start, len(code) if stop is None else stop
    while k < stop:
        if not re.search(r"\bfunction\b", code[k]):
            k += 1
            continue
        body = block_from(code, k)
        last = min(body[-1][0] if body else k, stop - 1)
        name = NAMED.search(code[k])
        own, m = {k}, k + 1
        while m <= last:
            if NAMED.search(code[m]):
                inner = functions_of(code, m, last + 1)
                first_inner = next(f for f in inner if f[0] == m)
                found.append(first_inner)
                found += [f for f in inner if m < f[0] <= first_inner[1]]
                m = first_inner[1] + 1
            else:
                own.add(m)
                m += 1
        found.append((k, last, (name.group(1) or name.group(2)) if name else None, own))
        k = last + 1
    return found


def written_on_leave(code: list, calls: list, outer: list) -> bool:
    """True when leaving (or an autosave) reaches a DataStore write in this file, through any number of its functions."""
    writes = {c[0] for c in calls if c[1] != "Get"}
    named = {name: (first, last) for first, last, name, _ in outer if name}
    todo, done = [], set()
    for k, c in enumerate(code):
        m = re.search(r"PlayerRemoving\s*:\s*Connect\s*\(\s*(\w+)", c)
        if m and m.group(1) in named:
            todo.append(m.group(1))
        elif m:
            body = block_from(code, k)
            todo.append((k, body[-1][0] if body else k))
    todo += [name for name in named if re.search(r"(?i)auto_?save", name)]
    while todo:
        item = todo.pop()
        if item in done:
            continue
        done.add(item)
        first, last = named[item] if isinstance(item, str) else item
        if any(first <= line <= last for line in writes):
            return True
        text = "\n".join(code[first : last + 1])
        todo += [name for name in named if re.search(rf"\b{name}\b", text)]
    return False


def read_then_written(code: list, calls: list, outer: list):
    """Line of a SetAsync whose key was read earlier in the same outer function, directly or through a helper of this file."""
    helpers = {"Get": {}, "Set": {}}
    for _, _, name, own in outer:
        for line, kind, key, _ in calls:
            if name and kind in helpers and line in own:
                helpers[kind].setdefault(name, []).append(key)
    for first, _, name, own in outer:
        found = [(line, kind, key) for line, kind, key, _ in calls if line in own]
        for line in sorted(own - {first}):
            for kind, named in helpers.items():
                for helper, keys in named.items():
                    m = re.search(rf"(?<![\w.:]){helper}\s*\(", code[line]) if helper != name else None
                    if m:
                        spans = arguments_at(code[line], m.end())
                        # a helper that is handed the key: use what the caller gives it
                        given = code[line][spans[0][0] : spans[0][1]] if spans else ""
                        found += [(line, kind, key if re.search(r"[\"'`]", key) else given) for key in keys]
        for line, kind, key in sorted(found):
            if kind == "Set" and any(k2 == "Get" and l2 <= line and may_be_same_key(key, other) for l2, k2, other in found):
                return line
    return None


PARAMS = re.compile(r"function\s*([\w.:]*)\s*\(([^)]*)\)")


def remote_methods(sources) -> set:
    """Method names connected to a remote as Module.method: their bodies may be in another file."""
    return {name for source in sources for name in re.findall(rf"{REMOTE}\s*\w+[.:](\w+)", source)}


def handlers(code: list, entry_points: set, methods: set) -> list:
    """(line index, client-supplied parameter names, body lines) for every function a client can call."""
    found = []
    for i, line in enumerate(code):
        for m in PARAMS.finditer(line):
            name = m.group(1)
            if name:
                exposed = name in entry_points if re.fullmatch(r"\w+", name) else re.split(r"[.:]", name)[-1] in methods
            else:
                before = line[: m.start()]
                alias = re.search(r"([\w.]+)\s*=\s*$", before)
                exposed = re.search(rf"{REMOTE}\s*$", before) is not None or (alias is not None and "." in alias.group(1) and alias.group(1).split(".")[-1] in methods)
            if exposed:
                names = [p.split(":")[0].strip() for p in m.group(2).split(",")]
                # Module:method(player, x) and Module.method(player, x) both get the player first.
                found.append((i, [n for n in names[1:] if re.fullmatch(r"\w+", n)], block_from(code, i)))
    return found


CHECKER = r"(?i:valid|check|sanit|clamp|integer|positive|inrange|isfinite|is\w*number|assert)"


def has_lower_bound(text: str, p: str) -> bool:
    """True when the value is kept from being negative (or goes through something named like a check)."""
    return re.search(
        rf"\b{p}\s*<=?\s*(?:0|1|\w*[mM]in\w*)\b|\b{p}\s*>=?\s*(?:0|1|\w*[mM]in\w*)\b|\b(?:0|1)\s*<=?\s*{p}\b|\b(?:0|1)\s*>=?\s*{p}\b"
        rf"|math\.(?:clamp|abs|max)\s*\(\s*{p}\b|\b\w*{CHECKER}\w*\s*\([^)]*\b{p}\b",
        text,
    ) is not None


def client_value_leads(code: list, entry_points: set, methods: set) -> list:
    """Follow each value the client sent through its handler. Yields (line number, id, severity, message)."""
    out = []
    for start, params, body in handlers(code, entry_points, methods):
        text = "\n".join(c for _, c in body)

        def at(pattern):
            return next((j + 1 for j, c in body if re.search(pattern, c)), None)

        for param in params:
            # `local amount = tonumber(raw)` carries the client's value under a new name.
            names = [param] + re.findall(rf"local\s+(\w+)(?:\s*:\s*[\w?]+)?\s*=\s*(?:tonumber\s*\(\s*)?(?:math\.(?:floor|round)\s*\(\s*)?{param}\b(?!\s*[.:\[])", text)
            for p in dict.fromkeys(names):
                math_line = at(rf"[-+*]=.*(?<![\w.]){p}\b(?!\s*[.:\[(])|=[^=].*[-+*/]\s*{p}\b(?!\s*[.:\[(])|=[^=].*(?<![\w.]){p}\s*[-+*/]")
                if math_line and not any(has_lower_bound(text, n) for n in names):
                    out.append((math_line, "SEC-12", "High", f"client number '{p}' changes state with no lower bound: a negative, fractional, or NaN value passes a typeof check"))
                touched = at(rf"\b{p}\s*:\s*(?:Destroy|ClearAllChildren|BreakJoints|SetNetworkOwner|PivotTo|SetAttribute)\s*\(|^\s*{p}(?:\.\w+)+\s*[-+]?=[^=]|\b{p}\.Humanoid\s*:\s*TakeDamage")
                if touched and not re.search(rf"\b{p}\s*:\s*(?:IsDescendantOf|HasTag|GetAttribute)|IsAncestorOf\s*\(\s*{p}|HasTag\s*\([^)]*\b{p}\b|\.Magnitude|GetPlayerFromCharacter\s*\(\s*{p}|\w*{CHECKER}\w*\s*\([^)]*\b{p}\b", text):
                    out.append((touched, "SEC-13", "High", f"client-chosen instance '{p}' is changed with no check of what or where it is: any part or player can be targeted"))
                picked = at(rf"(?:FindFirstChild\w*|WaitForChild)\s*\(\s*{p}\b|\[\s*{p}\s*\]")
                if picked and re.search(r":Clone\s*\(", text) and not re.search(r"(?i)own|inventory|price|cost|unlock|allow(?:ed|list)|shop|purchas", text):
                    out.append((picked, "SEC-14", "High", f"client-chosen name '{p}' decides what is cloned, with no ownership or price check: any item can be taken"))
                shown = at(rf"FireAllClients\s*\([^)]*(?<![\w.]){p}\b|\.Text\s*=\s*{p}\b")
                is_text = re.search(rf"type(?:of)?\s*\(\s*{p}\s*\)\s*[~=]=\s*[\"']string|#\s*{p}\b", text) or re.fullmatch(r"(?i)\w*(?:text|message|msg|title|caption|bio)\w*", p)
                if shown and is_text and "FilterStringAsync" not in text:
                    out.append((shown, "SEC-15", "High", f"client text '{p}' is shown to others without TextService filtering"))
                sent = at(rf"(?:RequestAsync|GetAsync|PostAsync|Url\s*=).*(?<![\w.]){p}\b")
                if sent and re.search(r"HttpService|RequestAsync|PostAsync|Url\s*=", text):
                    out.append((sent, "SEC-17", "High", f"client value '{p}' reaches an HTTP request: the client chooses where or what the server sends"))
    for i, c in enumerate(code):
        prompt = re.search(r"PromptProductPurchaseFinished\s*:\s*Connect\s*\(\s*(\w+)", c)
        if prompt:
            opened = next((k for k, l in enumerate(code) if re.search(rf"function\s+{prompt.group(1)}\s*\(", l)), i)
            changed = next((j + 1 for j, bc in block_from(code, opened) if re.search(r"[-+]=|\.Value\s*=", bc) or GRANT_NAMES.search(bc)), None)
            if changed:
                out.append((changed, "SEC-18", "High", "grants inside PromptProductPurchaseFinished: a client can fire it without paying; grant in ProcessReceipt"))
    named = r"table\.find\s*\([^,]+,\s*\w+\.Name\s*\)|(?i:admin|owner|mods?|staff|whitelist|banned)\w*\s*\[\s*\w+\.Name\s*\]|\b(?:player|plr|speaker|sender)\w*\.Name\s*[~=]=\s*(?:[\"']|\w*(?i:admin|owner|mod|staff))"
    if re.search(r"(?i)admin|owner|moderator|staff|whitelist|banned", "\n".join(code)):
        for i, c in enumerate(code, 1):
            if re.search(named, c):
                out.append((i, "SEC-16", "Medium", "permission decided by player.Name: names change hands; compare UserId or a group rank"))
                break
    return out


def project_map(files) -> str:
    """Every remote with who handles and who fires it, then every store: the first page of a review."""
    remotes, stores = {}, {}

    def note(name, role, where):
        remotes.setdefault(name, {}).setdefault(role, []).append(where)

    for path in files:
        code = without_comments(path.read_text(encoding="utf-8", errors="replace")).splitlines()
        aliases = {}
        for i, line in enumerate(code, 1):
            m = re.search(r"local\s+(\w+)(?:\s*:\s*\w+)?\s*=\s*(.*(?:WaitForChild|FindFirstChild|Remotes?|Events?|ReplicatedStorage|Net\.remote).*)$", line)
            if m:
                last = re.findall(r"[\"'](\w+)[\"']|\.(\w+)", m.group(2))
                if last:
                    aliases[m.group(1)] = next(part for part in last[-1] if part)
            where = f"{path}:{i}"

            def named(expression):
                last = re.findall(r"[\"'](\w+)[\"']|(\w+)", expression)
                name = next(part for part in last[-1] if part) if last else expression
                return aliases.get(name, name)

            owner = r"((?:\w+(?:\([^()]*\))?[.:])*\w+(?:\([^()]*\))?)"
            for m in re.finditer(owner + r"\s*\.\s*(OnServerEvent|OnServerInvoke)\b", line):
                note(named(m.group(1)), "server handles", where)
            for m in re.finditer(owner + r"\s*:\s*(?:FireServer|InvokeServer)\s*\(", line):
                note(named(m.group(1)), "client sends", where)
            for m in re.finditer(owner + r"\s*:\s*(?:FireClient|FireAllClients)\s*\(", line):
                note(named(m.group(1)), "server sends", where)
            for m in re.finditer(r"\bNet\.on\(\s*[\"'](\w+)", line):
                note(m.group(1), "server handles", where + " (registry)")
            for m in re.finditer(r"\bname\s*=\s*[\"'](\w+)[\"'].*\bvalidate\s*=", line):
                note(m.group(1), "declared", where + " (registry)")
            for m in re.finditer(r"Get(?:Ordered)?DataStore\s*\(\s*([\"'][^\"']+[\"']|\w+)|Get(?:HashMap|SortedMap|Queue)\s*\(\s*([\"'][^\"']+[\"']|\w+)", line):
                stores.setdefault((m.group(1) or m.group(2)).strip("\"'"), []).append(where)
    lines = [f"Remotes ({len(remotes)}):"]
    for name, roles in sorted(remotes.items()):
        remark = ""
        if "client sends" in roles and "server handles" not in roles:
            remark = "   <- no server handler found in these files"
        elif "server handles" in roles and "client sends" not in roles:
            remark = "   <- no client sends it here: unused, or called from a file not scanned. Exploiters can still call it"
        lines.append(f"  {name}{remark}")
        lines += [f"    {role}: {', '.join(places)}" for role, places in roles.items()]
    lines.append(f"Stores ({len(stores)}):")
    lines += [f"  {name}: {', '.join(places)}" for name, places in sorted(stores.items())]
    return "\n".join(lines)


def scan(path: Path, methods: set = frozenset()):
    src = path.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    joined = without_comments(src)
    code = joined.splitlines()
    joined = inline_named_handlers(joined)
    entry_points = named_handlers("\n".join(code))
    leads = []

    def add(line, rid, sev, msg):
        leads.append((SEV[sev], str(path), line, rid, sev, msg))

    def first(pattern):
        for i, c in enumerate(code, 1):
            if re.search(pattern, c):
                return i
        return 1

    pathlow = str(path).lower().replace("\\", "/")
    shared = any(k in pathlow for k in ("replicatedstorage", "/client", "starterplayer", "startergui", "/shared"))

    has_remote = re.search(REMOTE, joined) is not None
    if not any(l.strip() == "--!strict" for l in lines[:3]):
        add(1, "SEC-07", "Low", "no --!strict: weaker type guarantees")
    unquoted = without_comments(src, keep_strings=False)
    if re.search(r"\bloadstring\b", unquoted):
        add(unquoted[: unquoted.index("loadstring")].count("\n") + 1, "SEC-01", "Critical", "loadstring: arbitrary code execution")
    if ":InvokeClient" in joined:
        add(first(r":InvokeClient"), "SEC-02", "High", "InvokeClient: a malicious client can hang the server thread")
    if has_remote and handlers_take_payload(joined) and not re.search(r"\b(?:typeof|type)\s*\(|\bvalidate\w*\s*\(|\bSchema\.", joined):
        add(first(REMOTE), "SEC-03", "High", "remote handler with no typeof/type validation")
    if has_remote and handlers_take_payload(joined) and not re.search(r"(?i)rate|limit|cooldown|debounce|tryConsume|lastFire|throttle|burst|perSecond|os\.clock\(\)\s*-", joined):
        bodies = "\n".join(c for _, _, body in handlers(code, entry_points, methods) for _, c in body)
        costly = not bodies or re.search(r"[-+]=|:Fire|Async\s*\(|:Clone\s*\(|Instance\.new|:Destroy|Raycast|InBox|InRadius|TakeDamage|:Get\w+s\s*\(|\bwait\s*\(|\w+\.\w+\s*\(", bodies)
        add(first(REMOTE), "SEC-09", "Medium" if costly else "Low", "remote handler with no visible rate limit or cooldown")
    if re.search(r"\brequire\s*\(\s*\d{5,}\s*\)", joined):
        add(first(r"\brequire\s*\(\s*\d{5,}"), "SEC-10", "Critical", "require by asset id: runs code its owner can change at any time; the usual free-model backdoor")
    for i, c in enumerate(code, 1):
        if len(re.findall(r"\\\d{2,3}|\\x[0-9a-fA-F]{2}", c)) >= 20 or len(c) > 5000:
            add(i, "SEC-11", "High", "obfuscated code: unreadable on purpose, treat as a backdoor until explained")
            break
    m = CLIENT_PARAM.search(joined)
    if m:
        add(joined[: m.start()].count("\n") + 1, "SEC-04", "High", f"handler takes client-supplied '{m.group(1)}': server must compute it")
    for i, l in enumerate(lines, 1):
        if "discord.com/api/webhooks/" in l or re.search(r"(?i)(api[_-]?key|secret|token|webhook)\w*\s*=\s*[\"'][^\"']{8,}[\"']", l):
            add(i, "SEC-05", "Critical", "secret-looking string literal: use the Secrets store")
    if shared and re.search(r"DataStoreService|GetSecret|RequestAsync", joined):
        add(first(r"DataStoreService|GetSecret|RequestAsync"), "SEC-06", "High", "server-only API in a client-readable location")
    if "OnServerEvent" in joined and re.search(r"GetAttribute\s*\(", joined):
        add(first(r"GetAttribute\s*\("), "SEC-08", "Low", "Attribute read in a remote-handling file: confirm the instance is server-owned")
    if re.search(r"GetJoinData|TeleportData", joined):
        add(first(r"GetJoinData|TeleportData"), "DUP-09", "Medium", "join/teleport data: client-forgeable, never grant from it")

    for line, rule, severity, message in client_value_leads(code, entry_points, methods):
        add(line, rule, severity, message)

    closing = set()
    for i, c in enumerate(code):
        if "BindToClose" in c:
            closing |= {j for j, _ in block_from(code, i)}
    if re.search(r"PlayerAdded\s*:\s*Connect", joined) and not any("GetPlayers" in c for i, c in enumerate(code) if i not in closing):
        add(first(r"PlayerAdded\s*:\s*Connect"), "LIFE-01", "Low", "PlayerAdded with no loop over GetPlayers(): anyone who joined before this line ran is skipped")
    if "BindToClose" in joined and re.search(r"PlayerRemoving\s*:\s*Connect", joined) and re.search(r"DataStore|[sS]ave", joined) and not re.search(r"(?i)in_?flight|pending|remaining|activeSaves|saving", joined):
        add(first(r"BindToClose"), "DUP-13", "High", "BindToClose does not wait for saves PlayerRemoving already started: the last player's save can be lost")

    uses_ds = "DataStoreService" in joined or "GetDataStore" in joined
    memory_only = "MemoryStoreService" in joined and not uses_ds  # expiring caches, not saves
    ordered_only = "GetOrderedDataStore" in joined and "GetDataStore" not in joined  # a leaderboard copy
    calls = [] if memory_only else store_calls(joined, unquoted)
    gets, sets = ([c for c in calls if c[1] == kind] for kind in ("Get", "Set"))
    writes = [c for c in calls if c[1] != "Get"]
    # Player data held in memory and saved later needs a lock and a last save; a ban or a flag written at once does not.
    outer = functions_of(code)
    held = written_on_leave(code, calls, outer)
    race = read_then_written(code, calls, outer)
    fresh = re.compile(r"\{|true$|false$|[\d\"'`]|os\.time")
    later = next((c for c in sets if not fresh.match(c[3]) and any(may_be_same_key(g[2], c[2]) for g in gets)), None)
    if race is not None:
        add(race + 1, "DUP-01", "Critical", "GetAsync then SetAsync on the same key: two calls or servers overwrite each other, use UpdateAsync")
    elif later and held:
        add(later[0] + 1, "DUP-01", "Critical", "loaded with GetAsync, saved on leave with SetAsync: another server's newer save is overwritten, use UpdateAsync")
    elif later:
        keeper = any(name and re.search(r"(?i)load|save|profile|data", name) and later[0] in own for _, _, name, own in outer)
        add(later[0] + 1, "DUP-01", "High" if keeper else "Medium", "one function loads with GetAsync, another saves with SetAsync: if the saved value comes from the load, use UpdateAsync")
    else:
        for line, *_ in sets:
            add(line + 1, "DUP-02", "Low", "SetAsync replaces the whole value: fine for a flag or a fresh record, use UpdateAsync if the old value matters")
    if writes and not ordered_only:
        locked = re.search(r"JobId|ProfileStore|ProfileService|\block\b", joined, re.I)
        if held and "BindToClose" not in joined:
            add(writes[0][0] + 1, "DUP-03", "High", "player data saved on leave with no BindToClose save")
        if held and not locked:
            add(writes[0][0] + 1, "DUP-04", "High", "player data with no session-lock hint (JobId/lock/ProfileStore)")
        if not held and not sets and "BindToClose" not in joined and not locked:
            add(writes[0][0] + 1, "DUP-04", "Low", "DataStore writes with no lock or BindToClose: fine when written at once, not for data kept in memory")
    if uses_ds and "UpdateAsync" in joined and re.search(r"[jJ]obId\s*[~=]=|[~=]=\s*(?:game\.)?[jJ]obId", joined) and "GenerateGUID" not in joined:
        add(first(r"[jJ]obId\s*[~=]=|[~=]=\s*(?:game\.)?[jJ]obId"), "DUP-11", "High", "session lock compared by JobId only: a same-server rejoin passes it and can load pre-save data")
    for i, c in enumerate(code, 1):
        if re.search(r"function\s+[\w.:]*[aA]ccept\w*\s*\(", c) and re.search(r"(?i)trade", joined) and not re.search(r"(?i)revision|version|offerId|hash", joined):
            add(i, "DUP-12", "High", "trade accept with no offer revision: the offer can be swapped just before the click arrives")
            break
    if "ProcessReceipt" in joined and "PurchaseId" not in joined:
        add(first(r"ProcessReceipt"), "DUP-05", "Critical", "ProcessReceipt never records PurchaseId: purchases can be granted twice")
    if uses_ds and re.search(r"Backpack|:GetChildren\s*\(", joined) and re.search(r"Backpack", joined):
        add(first(r"Backpack"), "DUP-08", "High", "persistence code reads Backpack/Tools: instances are not a source of truth")

    for i, c in enumerate(code):
        opened = re.search(r"function\s+(\w+)\s*\(", c)
        if HANDLER.search(c) or (opened and opened.group(1) in entry_points):
            body = block_from(code, i)
            y = next((j for j, bc in body if YIELD.search(bc)), None)
            if y is not None:
                mut = next((j for j, bc in body if j > y and MUTATE.search(bc)), None)
                if mut is not None:
                    add(i + 1, "DUP-06", "High", f"yield at line {y + 1} before a state change at line {mut + 1}: check-then-act race")
        if re.search(r"\.Touched\s*:\s*Connect|\.Triggered\s*:\s*Connect", c):
            body = block_from(code, i)
            grant = next((j for j, bc in body if GRANT_NAMES.search(bc) or re.search(r"[-+]=", bc)), None)
            # Studio-verified: handlers already queued in the same frame still run after Destroy,
            # so only a claim flag set before the grant stops repeat grants.
            claim = next((j for j, bc in body if CLAIM.search(bc)), None)
            if grant is not None and (claim is None or claim > grant):
                add(grant + 1, "DUP-10", "High", "touch/prompt handler grants before setting a claim flag: same-frame touches all grant (Destroy does not stop queued handlers)")
        if re.search(r"UpdateAsync\s*\(", c):
            body = block_from(code, i)
            for j, bc in body:
                if GRANT_NAMES.search(bc) or ":Fire" in bc:
                    add(j + 1, "DUP-07", "High", "side effect inside an UpdateAsync transform (it can run more than once)")
                    break

        if HOT.search(c):
            body = block_from(code, i)
            seen = False
            for j, bc in body:
                for pattern, label in ALLOC:
                    if pattern.search(bc):
                        add(j + 1, "PERF-01", "Medium", f"per-frame {label} in a hot callback")
                        seen = True
                        break
                if seen:
                    break
        if re.search(r"\bwhile\s+(?:true|task\.wait\s*\(\s*\))", c):
            waits = [m.group(1).strip() for x in code[i : i + 4] for m in re.finditer(r"(?<![\w.:])(?:task\.)?wait\s*\(([^()]*)\)", x)]
            if waits and not any(seconds(w, joined) >= 1 for w in waits):
                add(i + 1, "PERF-02", "Medium", "loop with a short wait: if it polls for a state change, use a signal")
        if re.search(r"table\.insert\s*\([^,]+,\s*1\s*,|table\.remove\s*\([^,)]+,\s*1\s*\)", c):
            add(i + 1, "PERF-04", "Medium", "front insert/remove is O(n): use a head index or swap-remove")
        if re.search(r"(?:Heartbeat|RenderStepped|Stepped)\s*:\s*Connect", c):
            indent = len(lines[i]) - len(lines[i].lstrip())
            for k in range(i - 1, max(-1, i - 25), -1):
                prev = code[k]
                if not prev.strip():
                    continue
                if len(lines[k]) - len(lines[k].lstrip()) < indent and re.search(r"^\s*for\b|CharacterAdded|ChildAdded|DescendantAdded|GetInstanceAddedSignal|PlayerAdded", prev):
                    add(i + 1, "PERF-05", "Medium", "frame connection created per instance/player/iteration: prefer one loop over a table")
                    break
        for pattern, sev, msg in DEPRECATED:
            if pattern.search(c):
                add(i + 1, "DEP", sev, msg)
        if re.search(r"\.Changed\s*:\s*Connect", c):
            add(i + 1, "PERF-10", "Low", ".Changed fires for every property: use GetPropertyChangedSignal")
    return leads


def scan_all(files) -> list:
    methods = remote_methods(without_comments(f.read_text(encoding="utf-8", errors="replace")) for f in files)
    return [lead for f in files for lead in scan(f, methods)]


def main(argv):
    show_map = "--map" in argv
    argv = [arg for arg in argv if arg != "--map"]
    files = []
    for arg in argv:
        p = Path(arg)
        files += sorted(p.rglob("*")) if p.is_dir() else [p]
    files = [f for f in files if f.suffix in (".lua", ".luau") and f.is_file()]
    if not files:
        print("no .lua/.luau files found")
        return 2
    if show_map:
        print(project_map(files))
        return 0
    leads = scan_all(files)
    same = {}
    for sev, file, line, rid, sname, msg in sorted(set(leads), key=lambda x: (x[0], x[1], x[2])):
        same.setdefault((sev, file, rid, sname, msg), []).append(line)
    for (_, file, rid, sname, msg), at in same.items():
        print(f"{file}:{','.join(map(str, at))}  {rid}  [{sname}]  {msg}")
    print(f"-- {len(leads)} leads in {len(files)} files. Leads only: read the code before reporting.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
