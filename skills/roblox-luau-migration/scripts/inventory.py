#!/usr/bin/env python3
"""Migration inventory for a folder of .lua/.luau scripts.

Usage: python3 inventory.py FOLDER_OR_FILES...
Prints a per-file table and totals: deprecated APIs, non-strict files, unsafe saves,
polling loops, and TestEZ usage. Heuristic: read each hit before changing code.
"""
import re
import sys
from collections import Counter
from pathlib import Path

CHECKS = [
    ("wait", re.compile(r"(?<![\w.:])wait\s*\(")),
    ("spawn", re.compile(r"(?<![\w.:])spawn\s*\(")),
    ("delay", re.compile(r"(?<![\w.:])delay\s*\(")),
    ("tick", re.compile(r"(?<![\w.:])tick\s*\(")),
    ("Instance.new(parent)", re.compile(r"Instance\.new\(\s*[\"'][\w]+[\"']\s*,\s*[^)\s]")),
    ("body movers", re.compile(r"\bBody(?:Velocity|Position|Gyro|Force|Thrust|AngularVelocity)\b")),
    ("Velocity", re.compile(r"\.(?:RotVelocity|Velocity)\b")),
    ("FindPartOnRay", re.compile(r"FindPartOnRay")),
    ("Region3", re.compile(r"FindPartsInRegion3|\bRegion3\.new")),
    ("Humanoid:LoadAnimation", re.compile(r"[Hh]umanoid\w*:LoadAnimation")),
    ("GetMouse", re.compile(r":GetMouse\s*\(")),
    ("lowercase connect", re.compile(r":(?:connect|disconnect)\s*\(")),
    ("Remove()", re.compile(r":Remove\s*\(\s*\)")),
    ("game.Workspace", re.compile(r"game\.Workspace")),
    ("unpack/getn", re.compile(r"(?<![\w.])unpack\s*\(|table\.getn")),
    ("getfenv/setfenv", re.compile(r"\b(?:getfenv|setfenv)\b")),
    ("collectgarbage", re.compile(r"\bcollectgarbage\s*\(")),
    ("ContextActionService", re.compile(r"ContextActionService\s*:\s*BindAction")),
    ("reserved-server access codes", re.compile(r"ReserveServerAsync|ReservedServerAccessCode|ShouldReserveServer")),
    ("TeleportPartyAsync", re.compile(r"TeleportPartyAsync")),
    ("Motor6D C0/C1", re.compile(r"\.C[01]\s*=")),
    ("collision group API", re.compile(r"SetPartCollisionGroup|CreateCollisionGroup")),
    ("loadstring", re.compile(r"\bloadstring\b")),
    ("SetAsync", re.compile(r"\bSetAsync\s*\(")),
    ("polling loop", re.compile(r"\bwhile\s+(?:true\s+do|(?:task\.)?wait\s*\()")),
    ("TestEZ", re.compile(r"TestEZ|\.to\.equal\(|\.to\.be\.")),
]


def strip_comments(text: str) -> str:
    text = re.sub(r"--\[(=*)\[.*?\]\1\]", "", text, flags=re.S)
    return "\n".join(re.sub(r"--(?!!).*", "", line) for line in text.splitlines())


def scan(path: Path):
    raw = path.read_text(encoding="utf-8", errors="replace")
    code = strip_comments(raw)
    counts = Counter()
    for name, pattern in CHECKS:
        hits = len(pattern.findall(code))
        if hits:
            counts[name] = hits
    head = raw.lstrip().splitlines()[:3]
    mode = next((line.strip() for line in head if line.strip().startswith("--!") and line.strip()[3:] in ("strict", "nonstrict", "nocheck")), "(none)")
    if mode != "--!strict":
        counts["not strict"] = 1
    if "GetAsync" in code and "SetAsync" in code:
        counts["GetAsync+SetAsync"] = 1
    return counts, mode


def main(argv):
    files = []
    for arg in argv:
        p = Path(arg)
        files += sorted(f for f in p.rglob("*") if f.suffix in (".lua", ".luau")) if p.is_dir() else [p]
    if not files:
        print("no .lua/.luau files found")
        return 2
    totals = Counter()
    rows = []
    for f in files:
        counts, mode = scan(f)
        totals.update(counts)
        if counts:
            rows.append((sum(counts.values()), str(f), mode, counts))
    for _, name, mode, counts in sorted(rows, reverse=True):
        detail = ", ".join(f"{k} x{v}" for k, v in counts.most_common())
        print(f"{name}  [{mode}]  {detail}")
    print("\nTotals:")
    for name, count in totals.most_common():
        print(f"  {name}: {count}")
    print(f"\n{len(files)} files scanned, {len(rows)} need work. Heuristic counts: read each hit.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
