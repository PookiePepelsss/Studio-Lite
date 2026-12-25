#!/usr/bin/env python3
"""Apply the API swaps that are safe to do mechanically, and list the ones that are not.

  python3 codemod.py FOLDER_OR_FILES...           show a diff, change nothing
  python3 codemod.py --write FOLDER_OR_FILES...   apply it (commit first)

Strings and comments are never touched. Swaps that can change behavior are printed as
REVIEW lines with the reason instead of being applied.
"""
import difflib
import re
import sys
from pathlib import Path

CALL = r"(?<![\w.:])"
SAFE = [
    (re.compile(CALL + r"wait(?=\s*\()"), "task.wait"),
    (re.compile(CALL + r"delay(?=\s*\()"), "task.delay"),
    # spawn() always started its function later; defer keeps that order, task.spawn would not.
    (re.compile(CALL + r"spawn(?=\s*\()"), "task.defer"),
    (re.compile(r":connect(?=\s*\()"), ":Connect"),
    (re.compile(r":disconnect(?=\s*\()"), ":Disconnect"),
    (re.compile(r":findFirstChild(?=\s*\()"), ":FindFirstChild"),
    (re.compile(r":getChildren(?=\s*\()"), ":GetChildren"),
    (re.compile(r"\bgame\.Workspace\b"), "workspace"),
    (re.compile(CALL + r"unpack(?=\s*\()"), "table.unpack"),
    (re.compile(r"\bcollectgarbage\(\s*\"count\"\s*\)"), "gcinfo()"),
]
REVIEW = [
    (re.compile(CALL + r"tick\s*\("), "tick(): os.clock() for durations, os.time() for wall time; saved values need converting"),
    (re.compile(r"Instance\.new\([^()]*,"), "Instance.new(class, parent): set properties first, Parent last"),
    (re.compile(r":Remove\s*\(\s*\)"), "Remove(): Destroy(), or Parent = nil if the instance is used again"),
    (re.compile(r"=\s*task\.wait\s*\(|,\s*\w+\s*=\s*wait\s*\("), "wait() returned two values; task.wait() returns one"),
    (re.compile(r"\bwhile\s+(?:task\.)?wait\s*\("), "while wait() do: replace polling with an event, or while true with task.wait at the end"),
    (re.compile(r"\bBody(?:Velocity|Position|Gyro|Force|Thrust|AngularVelocity)\b"), "body mover: use a constraint and tune it again"),
    (re.compile(r"FindPartOnRay|FindPartsInRegion3"), "old spatial query: workspace:Raycast or GetPartBoundsInBox"),
    (re.compile(r"[Hh]umanoid\w*:LoadAnimation"), "Humanoid:LoadAnimation: load on the Animator inside the Humanoid"),
    (re.compile(r":GetMouse\s*\("), "GetMouse: UserInputService, or the Input Action System"),
    (re.compile(r":(?:clone|destroy|remove)\s*\("), "lowercase method: Clone/Destroy if this is an Instance; leave it if it is your own class"),
    (re.compile(r"\bSetAsync\s*\("), "SetAsync: see data-migration.md; never swap this mechanically"),
]
# Strings and comments, longest forms first, so code inside them is left alone.
OPAQUE = re.compile(
    r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`",
    re.S,
)


def transform(text: str, own_names: list) -> str:
    out, last = [], 0
    count_literal = SAFE[-1]
    text = count_literal[0].sub(count_literal[1], text)  # needs to see its own string argument
    for match in OPAQUE.finditer(text):
        out.append(swap(text[last : match.start()], own_names))
        found = match.group(0)
        if found.startswith("`"):  # only the {code} parts of an interpolated string are code
            found = re.sub(r"(?<!\\)\{[^{}]*\}", lambda part: swap(part.group(0), own_names), found)
        out.append(found)
        last = match.end()
    out.append(swap(text[last:], own_names))
    return "".join(out)


def swap(code: str, own_names: list) -> str:
    for pattern, replacement in SAFE[:-1]:
        if any(rf"{CALL}{name}(?=" in pattern.pattern for name in own_names):
            continue
        code = pattern.sub(replacement, code)
    return code


def shadowed(text: str) -> list:
    """Names the file defines itself: swapping those would change which function runs."""
    return [n for n in ("wait", "delay", "spawn", "unpack") if re.search(rf"\blocal\s+(?:function\s+)?{n}\b|\bfunction\s+{n}\b", text)]


def main(argv) -> int:
    write = "--write" in argv
    paths = []
    for arg in (a for a in argv if a != "--write"):
        p = Path(arg)
        paths += sorted(q for q in p.rglob("*") if q.suffix in (".lua", ".luau")) if p.is_dir() else [p]
    changed = 0
    for path in paths:
        before = path.read_text(encoding="utf-8")
        names = shadowed(before)
        if names:
            print(f"KEEP {path}: defines its own {', '.join(names)}; those calls are left alone")
        after = transform(before, names)
        if after != before:
            changed += 1
            if write:
                path.write_text(after, encoding="utf-8")
                print(f"wrote {path}")
            else:
                sys.stdout.writelines(difflib.unified_diff(before.splitlines(True), after.splitlines(True), str(path), str(path) + " (new)"))
        bare = OPAQUE.sub(lambda m: "\n" * m.group(0).count("\n"), after)
        for number, line in enumerate(bare.splitlines(), 1):
            for pattern, reason in REVIEW:
                if pattern.search(line):
                    print(f"REVIEW {path}:{number}  {reason}")
    print(f"-- {changed} of {len(paths)} files {'changed' if write else 'would change'}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
