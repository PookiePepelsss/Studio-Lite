#!/usr/bin/env python3
"""Heuristic lead generator for roblox-luau-reviewer.

Usage: python3 scan_luau.py PATH [PATH ...]   (files or folders; .lua/.luau)
Prints one lead per line:  file:line  ID  [severity]  message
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
        opens = len(re.findall(r"\bfunction\b", code)) + len(re.findall(r"\b(?:then|do|repeat)\b", code))
        opens -= len(re.findall(r"\belseif\b", code))
        closes = len(re.findall(r"\bend\b", code)) + len(re.findall(r"\buntil\b", code))
        depth += opens - closes
        if j > start:
            body.append((j, lines[j]))
        if depth <= 0 and j > start:
            break
    return body


def scan(path: Path):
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
    if has_remote and handlers_take_payload(joined) and not re.search(r"(?i)rate|limit|cooldown|debounce|tryConsume|lastFire|throttle|burst|perSecond", joined):
        add(first(REMOTE), "SEC-09", "Medium", "remote handler with no visible rate limit or cooldown")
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
    if memory_only:
        pass
    elif "GetAsync" in joined and "SetAsync" in joined:
        add(first(r"SetAsync"), "DUP-01", "Critical", "GetAsync then SetAsync: concurrent servers overwrite each other")
    elif re.search(r"\bSetAsync\s*\(", joined):
        add(first(r"SetAsync"), "DUP-02", "High", "SetAsync: use UpdateAsync for read-modify-write")
    if uses_ds and not ordered_only and "BindToClose" not in joined:
        add(first(r"GetDataStore"), "DUP-03", "High", "DataStore code with no BindToClose save")
    if uses_ds and not ordered_only and not re.search(r"JobId|ProfileStore|ProfileService|\block\b", joined, re.I):
        add(first(r"GetDataStore"), "DUP-04", "High", "DataStore code with no session-lock hint (JobId/lock/ProfileStore)")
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
        if re.search(r"\bwhile\s+(?:true|task\.wait\s*\(\s*\))", c) and any(re.search(r"(?<![\w.:])(?:task\.)?wait\s*\(", x) for x in code[i : i + 4]):
            add(i + 1, "PERF-02", "Medium", "loop with wait: if it polls for a state change, use a signal; a fixed-interval timer is fine")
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


def main(argv):
    files = []
    for arg in argv:
        p = Path(arg)
        files += sorted(p.rglob("*")) if p.is_dir() else [p]
    files = [f for f in files if f.suffix in (".lua", ".luau") and f.is_file()]
    if not files:
        print("no .lua/.luau files found")
        return 2
    leads = []
    for f in files:
        leads += scan(f)
    for sev, file, line, rid, sname, msg in sorted(set(leads), key=lambda x: (x[0], x[1], x[2])):
        print(f"{file}:{line}  {rid}  [{sname}]  {msg}")
    print(f"-- {len(leads)} leads in {len(files)} files. Leads only: read the code before reporting.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
