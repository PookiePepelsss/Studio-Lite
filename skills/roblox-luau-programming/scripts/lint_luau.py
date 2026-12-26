#!/usr/bin/env python3
"""Heuristic checker for the roblox-luau-programming fail criteria.

Usage: python3 lint_luau.py FILE_OR_MARKDOWN [...]
Markdown files are scanned by their ```lua / ```luau fenced blocks (each block is
checked as its own script). Heuristics, not a parser: read every flag manually.
Exit code 1 when any file has a failure.
"""
import re
import sys
from pathlib import Path

LITERAL_LOCAL = re.compile(
    r"^(?:local|const)\s+\w+(?:\s*:\s*[^=]+)?\s*=\s*(?:-?[\d][\d_.eE+-]*|\"[^\"]*\"|'[^']*'|true|false)\s*(?:--.*)?$"
)
ALLCAPS_LOCAL = re.compile(r"^(?:local|const)\s+[A-Z][A-Z0-9_]{2,}\b(?!.*(?:GetService|require)\s*\()")
CONFIG_TABLE = re.compile(r"^(?:local|const)\s+(?:CONFIG|Config|SETTINGS|Settings|CONSTANTS|Constants)\b")
DEPRECATED = [
    (re.compile(r"(?<![\w.:])wait\s*\("), "wait() -> task.wait"),
    (re.compile(r"(?<![\w.:])spawn\s*\("), "spawn() -> task.spawn"),
    (re.compile(r"(?<![\w.:])delay\s*\("), "delay() -> task.delay"),
    (re.compile(r"(?<![\w.:])tick\s*\("), "tick() -> os.clock/os.time"),
    (re.compile(r"\bBody(?:Velocity|Position|Gyro|Force|Thrust|AngularVelocity)\b"), "Body movers"),
    (re.compile(r":connect\s*\("), ":connect -> :Connect"),
    (re.compile(r"FindPartOnRay"), "FindPartOnRay -> Raycast"),
    (re.compile(r"Instance\.new\(\s*[\"'][\w]+[\"']\s*,\s*[^)\s]"), "Instance.new(class, parent)"),
    (re.compile(r"\.(?:RotVelocity|Velocity)\b(?!\s*=\s*nil)"), "Velocity -> AssemblyLinearVelocity"),
    (re.compile(r"game\.Workspace"), "game.Workspace -> workspace"),
    (re.compile(r"\bloadstring\b"), "loadstring banned"),
    (re.compile(r":InvokeClient\s*\("), "InvokeClient banned"),
    (re.compile(r"(?<![\w.])unpack\s*\(|table\.getn"), "unpack/table.getn -> table.unpack/#t"),
    (re.compile(r"FindPartsInRegion3|\bRegion3\.new"), "Region3 -> GetPartBoundsInBox/InRadius"),
    (re.compile(r"[Hh]umanoid\w*:LoadAnimation"), "Humanoid:LoadAnimation -> Animator:LoadAnimation"),
    (re.compile(r":GetMouse\s*\("), "GetMouse -> UserInputService/ContextActionService"),
    (re.compile(r":disconnect\s*\("), ":disconnect -> :Disconnect"),
    (re.compile(r":Remove\s*\(\s*\)"), "Instance:Remove -> Destroy"),
    (re.compile(r"\b(?:getfenv|setfenv)\b"), "getfenv/setfenv banned"),
    (re.compile(r"\bcollectgarbage\s*\("), "collectgarbage -> gcinfo"),
    (re.compile(r"ContextActionService\s*:\s*BindAction"), "ContextActionService -> Input Action System"),
    (re.compile(r"ReserveServerAsync|ReservedServerAccessCode|ShouldReserveServer"), "reserved-server access codes -> ReservedServerId"),
    (re.compile(r"TeleportPartyAsync"), "TeleportPartyAsync -> TeleportAsync with all members"),
    (re.compile(r"SetPartCollisionGroup|CreateCollisionGroup"), "collision group API -> part.CollisionGroup/RegisterCollisionGroup"),
]
HOT_SIGNALS = re.compile(r"(?:Heartbeat|RenderStepped|PreRender|PreSimulation|PostSimulation|Stepped)\s*:\s*Connect\s*\(|BindToRenderStep\s*\(")
ALLOC = [
    (re.compile(r"\bfunction\s*\("), "closure"),
    (re.compile(r"(?<![\w\]\)])\{"), "table constructor"),
    (re.compile(r"\.\."), "string concat"),
    (re.compile(r"string\.format|`[^`]*\{"), "string format/interpolation"),
    (re.compile(r":GetPlayers\s*\(|:GetChildren\s*\(|:GetDescendants\s*\("), "array-returning call"),
    (re.compile(r"Instance\.new\s*\("), "Instance.new"),
]
CLIENT_NAMES = re.compile(r"(?:OnServerEvent\s*:\s*(?:Connect|Once)\s*\(|OnServerInvoke\s*=)\s*function\s*\(\s*\w+\s*,[^)]*\b(damage|dmg|amount|price|cost|reward|coins?|userid|key|datastorekey|result)\b", re.I)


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


def handlers_take_payload(joined: str) -> bool:
    """False when every remote handler is an inline function with at most the player parameter."""
    connects = re.findall(r"(?:OnServerEvent\s*:\s*(?:Connect|Once)\s*\(|OnServerInvoke\s*=)\s*(function\s*\(([^)]*)\))?", joined)
    if not connects:
        return False
    for whole, params in connects:
        if not whole:
            return True  # named handler: cannot see its parameters
        if len([p for p in params.split(",") if p.strip()]) > 1:
            return True
    return False


def blocks_of(path: Path):
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".md":
        found = re.findall(r"```(?:lua|luau)\n(.*?)```", text, re.S)
        for i, block in enumerate(found, 1):
            yield f"{path.name}#block{i}", block
    else:
        yield path.name, text


def hot_blocks(lines):
    """Yield (start_index, [lines]) for each hot-path callback body (depth heuristic)."""
    for i, line in enumerate(lines):
        if not HOT_SIGNALS.search(line):
            continue
        depth = 0
        body = []
        for j in range(i, len(lines)):
            code = lines[j]
            opens = len(re.findall(r"\bfunction\b", code)) + len(re.findall(r"\b(?:then|do|repeat)\b", code))
            opens -= len(re.findall(r"\belseif\b", code))
            closes = len(re.findall(r"\bend\b", code)) + len(re.findall(r"\buntil\b", code))
            depth += opens - closes
            if j > i:
                body.append((j, code))
            if depth <= 0 and j > i:
                break
        yield i, body


def check(name: str, src: str):
    problems = []
    if re.match(r"\s*(?:--!strict\s*)?--\s*(?:OLD|BAD)\b", src):
        return problems  # deliberate before-example in documentation
    lines = src.splitlines()
    code_lines = without_comments(src).splitlines()
    first = next((l.strip() for l in lines if l.strip()), "")
    if first != "--!strict" and not any(l.strip() == "--!strict" for l in lines[:3]):
        problems.append("missing --!strict at top")

    def reassigned(line: str) -> bool:
        """Module state that starts at a literal and is assigned later is not a fixed value."""
        m = re.match(r"(?:local|const)\s+(\w+)", line)
        if not m:
            return False
        name = re.escape(m.group(1))
        return any(re.match(rf"\s*{name}\s*(?:[-+*/]|\.\.)?=[^=]", other) or re.search(rf"[,\s]{name}\s*=[^=]", other.split("--")[0]) and not other.lstrip().startswith(("local", "const")) for other in lines if other is not line)

    top_literals = [l for l in lines if (l and not l[0].isspace()) and (LITERAL_LOCAL.match(l) or ALLCAPS_LOCAL.match(l) or CONFIG_TABLE.match(l)) and not (LITERAL_LOCAL.match(l) and reassigned(l))]
    if top_literals:
        problems.append(f"top-level fixed-value locals ({len(top_literals)}): {top_literals[0].strip()[:60]}")

    joined = "\n".join(code_lines)
    for pattern, label in DEPRECATED:
        if pattern.search(joined):
            problems.append(f"deprecated/banned: {label}")

    # MemoryStore entries expire by design: setting one is not an unsafe save.
    memory_only = "MemoryStoreService" in joined and "DataStoreService" not in joined
    if "GetAsync" in joined and "SetAsync" in joined and not memory_only:
        problems.append("GetAsync + SetAsync read-modify-write")
    if re.search(r"\bSetAsync\s*\(", joined) and "UpdateAsync" not in joined and not memory_only:
        problems.append("SetAsync without UpdateAsync")
    # A file that hands its store to one of these modules leaves locking, retries, and shutdown to it.
    delegated = re.search(r"require\([^)]*\b(?:PlayerData|SessionStore|ProfileStore)\b", joined) and not re.search(r":(?:Set|Update|Remove|Increment)Async\s*\(", joined)
    if "GetDataStore" in joined and "MockRoblox" not in joined and not delegated:  # specs only look inside the fake store
        if "BindToClose" not in joined:
            problems.append("DataStore code without BindToClose save")
        if not re.search(r"\bloaded\b", joined, re.I):
            problems.append("DataStore code without a loaded flag")
        if "UpdateAsync" not in joined and "SessionStore" not in joined:  # SessionStore wraps it
            problems.append("DataStore code without UpdateAsync")

    for start, body in hot_blocks(code_lines):
        for lineno, code in body:
            for pattern, label in ALLOC:
                if pattern.search(code):
                    problems.append(f"per-frame allocation ({label}) near line {lineno + 1}")
                    break
            else:
                continue
            break

    if CLIENT_NAMES.search(joined):
        problems.append("remote handler takes a client-supplied result/value (damage/price/key/...)")

    if re.search(r"\b(?:UpdateAsync|GetAsync|SetAsync|RequestAsync|IncrementAsync)\s*\(", joined):
        if not delegated and "pcall" not in joined and not re.search(r"\b[Rr]etry\b", joined):
            problems.append("external call (DataStore/HTTP) with no pcall or retry wrapper")
    if re.search(r"OnServerEvent|OnServerInvoke", joined) and handlers_take_payload(joined) and not re.search(r"\b(?:typeof|type)\s*\(|\bvalidate\w*\s*\(|\bSchema\.", joined):
        problems.append("remote handler with no typeof/type validation")

    uses_export = re.search(r"^export\s+(?:local|const|function)\b", src, re.M)
    if uses_export:
        header = "\n".join(lines[:6]).lower()
        if "beta" not in header:
            problems.append("beta feature (export) without a 'beta' note in the header")
        if re.search(r"^return\b", src, re.M):
            problems.append("export combined with a top-level return")
    return problems


def main(argv):
    failed = False
    for arg in argv:
        path = Path(arg)
        for name, src in blocks_of(path):
            problems = check(name, src)
            if problems:
                failed = True
                print(f"FAIL {name}")
                for p in problems:
                    print(f"  - {p}")
            else:
                print(f"ok   {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
