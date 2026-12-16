#!/usr/bin/env python3
"""Heuristic lead generator for roblox-luau-reviewer.

Usage: python3 scan_luau.py PATH [PATH ...]   (files or folders; .lua/.luau)
Prints one lead per line:  file:line  ID  [severity]  message
These are LEADS. Read the code before reporting anything; absence of a lead is not proof of safety.
"""
import re
import sys
from pathlib import Path

YIELD = re.compile(r"task\.wait\s*\(|:Wait\s*\(\s*\)|WaitForChild\s*\(|Async\s*\(|:InvokeServer\s*\(|PromptPurchase|task\.delay\s*\(")
MUTATE = re.compile(r"[-+]=|table\.(?:remove|insert)\s*\(|:Destroy\s*\(|\]\s*=[^=]")
HANDLER = re.compile(r"OnServerEvent\s*:\s*Connect\s*\(\s*function|\.Triggered\s*:\s*Connect\s*\(\s*function|\.Touched\s*:\s*Connect\s*\(\s*function|ProcessReceipt\s*=\s*function|function\s+\w*(?:[Tt]rade|[Ss]wap|[Gg]ift|[Tt]ransfer|[Ss]ell|[Bb]uy|[Pp]urchase|[Cc]raft|[Rr]edeem|[Cc]laim|[Cc]ollect|[Pp]ickup)\w*\s*\(")
HOT = re.compile(r"(?:Heartbeat|RenderStepped|PreRender|PreSimulation|PostSimulation|Stepped)\s*:\s*Connect\s*\(|BindToRenderStep\s*\(")
ALLOC = [
    (re.compile(r"\bfunction\s*\("), "closure"),
    (re.compile(r"(?<![\w\]\)])\{"), "table constructor"),
    (re.compile(r"\.\."), "string concat"),
    (re.compile(r":GetPlayers\s*\(|:GetChildren\s*\(|:GetDescendants\s*\("), "array-returning call"),
    (re.compile(r"Instance\.new\s*\("), "Instance.new"),
    (re.compile(r":FindFirstChild\w*\s*\(|:WaitForChild\s*\("), "instance lookup"),
]
CLIENT_PARAM = re.compile(r"OnServerEvent\s*:\s*Connect\s*\(\s*function\s*\(\s*\w+\s*,[^)]*\b(damage|dmg|amount|price|cost|reward|coins?|money|userid|key|result|count|quantity)\b", re.I)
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


def handlers_take_payload(joined: str) -> bool:
    """False when every OnServerEvent handler is an inline function with at most the player parameter."""
    connects = re.findall(r"OnServerEvent\s*:\s*Connect\s*\(\s*(function\s*\(([^)]*)\))?", joined)
    if not connects:
        return False
    for whole, params in connects:
        if not whole:
            return True  # named handler: cannot see its parameters
        if len([p for p in params.split(",") if p.strip()]) > 1:
            return True
    return False


def strip(line: str) -> str:
    return re.sub(r"--(?!!).*", "", line)


def block_from(lines, start):
    """Return [(index, code)] of the function body opened on lines[start] (depth heuristic)."""
    depth, body = 0, []
    for j in range(start, len(lines)):
        code = strip(lines[j])
        opens = len(re.findall(r"\bfunction\b", code)) + len(re.findall(r"\b(?:then|do|repeat)\b", code))
        opens -= len(re.findall(r"\belseif\b", code))
        closes = len(re.findall(r"\bend\b", code)) + len(re.findall(r"\buntil\b", code))
        depth += opens - closes
        if j > start:
            body.append((j, code))
        if depth <= 0 and j > start:
            break
    return body


def scan(path: Path):
    src = path.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    code = [strip(l) for l in lines]
    joined = "\n".join(code)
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

    if not any(l.strip() == "--!strict" for l in lines[:3]):
        add(1, "SEC-07", "Low", "no --!strict: weaker type guarantees")
    if re.search(r"\bloadstring\b", joined):
        add(first(r"\bloadstring\b"), "SEC-01", "Critical", "loadstring: arbitrary code execution")
    if ":InvokeClient" in joined:
        add(first(r":InvokeClient"), "SEC-02", "High", "InvokeClient: a malicious client can hang the server thread")
    if "OnServerEvent" in joined and handlers_take_payload(joined) and not re.search(r"\b(?:typeof|type)\s*\(|\bvalidate\w*\s*\(|\bSchema\.", joined):
        add(first(r"OnServerEvent"), "SEC-03", "High", "remote handler with no typeof/type validation")
    if "OnServerEvent" in joined and handlers_take_payload(joined) and not re.search(r"(?i)rate|limit|cooldown|debounce|tryConsume|lastFire|throttle|burst|perSecond", joined):
        add(first(r"OnServerEvent"), "SEC-09", "Medium", "remote handler with no visible rate limit or cooldown")
    m = CLIENT_PARAM.search(joined)
    if m:
        add(joined[: m.start()].count("\n") + 1, "SEC-04", "High", f"handler takes client-supplied '{m.group(1)}': server must compute it")
    for i, l in enumerate(lines, 1):
        if re.search(r"(?i)(api[_-]?key|secret|token|webhook)\w*\s*=\s*[\"'][^\"']{8,}[\"']", l):
            add(i, "SEC-05", "Critical", "secret-looking string literal: use the Secrets store")
    if shared and re.search(r"DataStoreService|GetSecret|RequestAsync", joined):
        add(first(r"DataStoreService|GetSecret|RequestAsync"), "SEC-06", "High", "server-only API in a client-readable location")
    if "OnServerEvent" in joined and re.search(r"GetAttribute\s*\(", joined):
        add(first(r"GetAttribute\s*\("), "SEC-08", "Low", "Attribute read in a remote-handling file: confirm the instance is server-owned")
    if re.search(r"GetJoinData|TeleportData", joined):
        add(first(r"GetJoinData|TeleportData"), "DUP-09", "Medium", "join/teleport data: client-forgeable, never grant from it")

    uses_ds = "DataStoreService" in joined or "GetDataStore" in joined
    if "GetAsync" in joined and "SetAsync" in joined:
        add(first(r"SetAsync"), "DUP-01", "Critical", "GetAsync then SetAsync: concurrent servers overwrite each other")
    elif re.search(r"\bSetAsync\s*\(", joined):
        add(first(r"SetAsync"), "DUP-02", "High", "SetAsync: use UpdateAsync for read-modify-write")
    if uses_ds and "BindToClose" not in joined:
        add(first(r"GetDataStore"), "DUP-03", "High", "DataStore code with no BindToClose save")
    if uses_ds and not re.search(r"JobId|ProfileStore|ProfileService|\block\b", joined, re.I):
        add(first(r"GetDataStore"), "DUP-04", "High", "DataStore code with no session-lock hint (JobId/lock/ProfileStore)")
    if "ProcessReceipt" in joined and "PurchaseId" not in joined:
        add(first(r"ProcessReceipt"), "DUP-05", "Critical", "ProcessReceipt never records PurchaseId: purchases can be granted twice")
    if uses_ds and re.search(r"Backpack|:GetChildren\s*\(", joined) and re.search(r"Backpack", joined):
        add(first(r"Backpack"), "DUP-08", "High", "persistence code reads Backpack/Tools: instances are not a source of truth")

    for i, c in enumerate(code):
        if HANDLER.search(c):
            body = block_from(lines, i)
            y = next((j for j, bc in body if YIELD.search(bc)), None)
            if y is not None:
                mut = next((j for j, bc in body if j > y and MUTATE.search(bc)), None)
                if mut is not None:
                    add(i + 1, "DUP-06", "High", f"yield at line {y + 1} before a state change at line {mut + 1}: check-then-act race")
        if re.search(r"\.Touched\s*:\s*Connect|\.Triggered\s*:\s*Connect", c):
            body = block_from(lines, i)
            grant = next((j for j, bc in body if GRANT_NAMES.search(bc) or re.search(r"[-+]=", bc)), None)
            # Studio-verified: handlers already queued in the same frame still run after Destroy,
            # so only a claim flag set before the grant stops repeat grants.
            claim = next((j for j, bc in body if CLAIM.search(bc)), None)
            if grant is not None and (claim is None or claim > grant):
                add(grant + 1, "DUP-10", "High", "touch/prompt handler grants before setting a claim flag: same-frame touches all grant (Destroy does not stop queued handlers)")
        if re.search(r"UpdateAsync\s*\(", c):
            body = block_from(lines, i)
            for j, bc in body:
                if GRANT_NAMES.search(bc) or ":Fire" in bc:
                    add(j + 1, "DUP-07", "High", "side effect inside an UpdateAsync transform (it can run more than once)")
                    break

        if HOT.search(c):
            body = block_from(lines, i)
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
