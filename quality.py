"""Judges each script edit: compares the script before and after and reports only the problems the edit added."""

import collections
import concurrent.futures
import json
import os
import re
import subprocess
import tempfile

import names
import typecheck
from core import config, fetch_string, place_key, run_json

LONG_FUNCTION = 150
SHOWN = 12
RULES = [
    (re.compile(r"^\s*pcall\("), "pcall result ignored: failures stay hidden"),
    (re.compile(r":SetAsync\("), "SetAsync can overwrite newer data: UpdateAsync"),
    (re.compile(r":InvokeClient\("), "InvokeClient can hang the server"),
    (re.compile(r"Instance\.new\([^(),]*,"), "Instance.new with a parent: set Parent last"),
    (re.compile(r"(?<![\w.:])wait\("), "wait: task.wait"),
    (re.compile(r"(?<![\w.:])spawn\("), "spawn: task.spawn"),
    (re.compile(r"(?<![\w.:])delay\("), "delay: task.delay"),
    (re.compile(r"(?<![\w.:])tick\("), "tick: os.clock or os.time"),
    (re.compile(r"[Hh]umanoid\w*:LoadAnimation"), "Humanoid:LoadAnimation: use the Animator"),
    (re.compile(r"\bBody(?:Velocity|Position|Gyro|Force|Thrust|AngularVelocity)\b"), "old body mover: use constraints"),
    (re.compile(r"FindPartOnRay|FindPartsInRegion3"), "old spatial query: Raycast or GetPartBoundsInBox"),
    (re.compile(r":Remove\(\)|:connect\(|:disconnect\("), "old method name"),
]
ASYNC = re.compile(r":(?:Get|Set|Update|Remove|Increment|Request|Post|GetSorted|Publish|Subscribe|Teleport)Async\(")
FRAME = re.compile(r"(?:Heartbeat|RenderStepped|PreRender|PreSimulation|PostSimulation|Stepped)\s*:\s*Connect\(\s*function|BindToRenderStep\(")
FRAME_COST = re.compile(r"Instance\.new\(|:GetDescendants\(|:GetChildren\(|:GetPlayers\(|:FindFirstChild\([^)]*true")
FUNCTION = re.compile(r"^(\s*)(?:local )?function\s+([\w.:]+)")
PAUSES = re.compile(r"wait\(|Async\(|:Wait\(|yield\(|\bbreak\b|\breturn\b|error\(")
FINDING = re.compile(r"^(?:[A-Za-z]:)?[^\[]*?([^\\/]+\.luau)(?: \[[^\]]*\])?[:(](\d+)[:,]\d+(?:-\d+)?\)?: (.*)$")

SOURCEMAP = """
local function node(inst)
	local children = {}
	for _, child in inst:GetChildren() do
		if child:IsA("LuaSourceContainer") or child:FindFirstChildWhichIsA("LuaSourceContainer", true) then
			children[#children + 1] = node(child)
		else
			children[#children + 1] = { name = child.Name, className = child.ClassName }
		end
	end
	return { name = inst.Name, className = inst.ClassName, path = if inst:IsA("LuaSourceContainer") then inst:GetFullName() else nil, children = if #children > 0 then children else nil }
end
local root = { name = "Game", className = "DataModel", children = {} }
for _, name in { "Workspace", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService", "ServerStorage", "StarterPlayer", "StarterGui", "StarterPack", "Players", "Lighting", "SoundService" } do
	local service = game:GetService(name)
	root.children[#root.children + 1] = if name == "Workspace" then { name = name, className = name } else node(service)
end
_G.__slSourcemap = HttpService:JSONEncode(root)
return #_G.__slSourcemap
"""
# The analyzer guessing about untyped code, or repeating the line above it: true or not, nothing to act on.
UNSURE = re.compile(r"\bunknown\b|\*error-type\*|~\(false\?\)|~nil|\bnever\b(?! used)|where t\d|generic|Unknown require|Available overloads|No valid instantiation|Type function instance|dynamic property access")
trees = {}


def code_only(source):
    """The source with comments and string contents blanked, line numbers unchanged."""

    def blank(match):
        text = match.group()
        if text.startswith("--") or (text[0] == "[" and len(text) > 1):
            return "\n" * text.count("\n")
        if text[0] in "\"'`":
            return text[0] + "\n" * text.count("\n") + text[0]
        return text

    return names.TOKEN.sub(blank, source)


def block_end(lines, start, indent):
    """Index of the line that closes the block opened at `start`."""
    for row in range(start + 1, len(lines)):
        if re.match(re.escape(indent) + r"(?:end|until)\b", lines[row]):
            return row
    return start


def lint(source, settings):
    """Every rule hit as (line, message)."""
    found = []
    lines = code_only(source).split("\n")
    if settings.get("require_strict", True) and not source.startswith("--!strict"):
        found.append((1, "not --!strict"))
    if settings.get("no_comments"):
        for row, line in enumerate(source.split("\n"), 1):
            if re.match(r"\s*--(?!!)", line):
                found.append((row, "comment (this project keeps none)"))
    for row, line in enumerate(lines):
        for pattern, message in RULES:
            if pattern.search(line):
                found.append((row + 1, message))
        if ASYNC.search(line) and "pcall" not in "\n".join(lines[max(0, row - 8) : row + 1]):
            found.append((row + 1, "service call without pcall"))
        indent = re.match(r"\s*", line).group()
        if FRAME.search(line):
            for inner in range(row + 1, block_end(lines, row, indent)):
                if FRAME_COST.search(lines[inner]):
                    found.append((inner + 1, "runs every frame: cache this"))
        if re.match(r"\s*while true do\s*$", line) and not PAUSES.search("\n".join(lines[row : block_end(lines, row, indent)])):
            found.append((row + 1, "endless loop never waits: freezes the game"))
        header = FUNCTION.match(line)
        if header and block_end(lines, row, indent) - row > LONG_FUNCTION:
            found.append((row + 1, f"{header.group(2)} is over {LONG_FUNCTION} lines: split it"))
    return found


def game_tree(root, index, studio_id):
    """The game's instance tree, so the analyzer can follow requires. Rebuilt when scripts come or go."""
    place = place_key(studio_id)
    shape = hash(tuple(sorted(index)))
    if trees.get(place, (None,))[0] != shape:
        run_json(SOURCEMAP, studio_id)
        trees[place] = (shape, fetch_string("_G.__slSourcemap", studio_id))
    files = {}
    for key, info in index.items():
        files.setdefault(info["path"], os.path.join(root, key).replace("\\", "/"))
    return trees[place][1], files


def analyze(tools, tree, files, sources, folder):
    """Type errors and warnings per script as {path: [(line, message)]}; `sources` maps paths to the text that stands in for theirs."""
    targets = {path: os.path.join(folder, os.path.basename(files[path])).replace("\\", "/") for path in sources}
    for path, source in sources.items():
        with open(targets[path], "w", encoding="utf-8", newline="") as handle:
            handle.write(source)

    def place(node):
        own = node.pop("path", None)
        if own in files:
            node["filePaths"] = [targets.get(own) or files[own]]
        for child in node.get("children") or []:
            place(child)

    top = json.loads(tree)
    place(top)
    sourcemap = os.path.join(folder, "sourcemap.json")
    with open(sourcemap, "w", encoding="utf-8") as handle:
        json.dump(top, handle)
    program, types = tools
    command = [program, "analyze", "--platform=roblox", "--formatter=plain", "--sourcemap=" + sourcemap, "--definitions=@roblox=" + types, *targets.values()]
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40 + 5 * len(targets), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    owner, found, mine = {os.path.basename(target): path for path, target in targets.items()}, {path: [] for path in sources}, None
    for raw in (done.stdout + "\n" + done.stderr).splitlines():
        match = FINDING.match(raw)
        if match:
            mine = found.get(owner.get(match.group(1)))
            if mine is not None:
                mine.append((int(match.group(2)), re.sub(r"^\(W\d\) |TypeError: ", "", match.group(3))))
        elif mine and raw.strip() and not raw.startswith("["):
            mine[-1] = (mine[-1][0], mine[-1][1] + " " + raw.strip())
    return {path: [(line, message) for line, message in rows if not UNSURE.search(message)] for path, rows in found.items()}


def typed(changes, types):
    """Type problems of all edited scripts before and after, in two runs of the checker however many scripts there are."""
    known = {path: pair for path, pair in changes.items() if types and path in types[2]}
    if not known:
        return {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as first, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as second:
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            before = pool.submit(analyze, *types, {path: pair[0] for path, pair in known.items()}, first)
            after = pool.submit(analyze, *types, {path: pair[1] for path, pair in known.items()}, second)
            return {path: (before.result()[path], after.result()[path]) for path in known}


def masked(message):
    """The message without the parts the analyzer names differently on every run."""
    message = re.sub(r"'[^']*'|`[^`]*`", "~", message)
    return re.sub(r"\b(?:tp?|T|U|V|W)\d*\b|\d+", "t", message)[:90]


def added(old, new, old_source, new_source):
    """Problems in `new` that were not in `old`, matched by text of the line so moved code stays quiet."""

    def key(item, lines):
        text = lines[item[0] - 1].strip() if 0 < item[0] <= len(lines) else ""
        return masked(item[1]), text

    old_lines, new_lines = old_source.split("\n"), new_source.split("\n")
    known = collections.Counter(key(item, old_lines) for item in old)
    kinds = collections.Counter(masked(item[1]) for item in old)
    fresh = []
    for item in new:
        k = key(item, new_lines)
        if known[k] > 0:
            known[k] -= 1
            kinds[k[0]] -= 1
        else:
            fresh.append(item)
    out = []
    for item in fresh:
        if kinds[masked(item[1])] > 0:
            kinds[masked(item[1])] -= 1
        else:
            out.append(item)
    return sorted(set(out))


def compare(path, old, new, types=None, problems=None):
    """New problems of one edited script. `types` is (tools, tree, files) or None; `problems` is what typed() found for it."""
    settings = config()
    found = [(line, "unknown name " + name) for line, name in names.undeclared(new)]
    found += added(lint(old, settings), lint(new, settings), old, new)
    problems = problems or typed({path: (old, new)}, types).get(path)
    if problems:
        seen = {line for line, _ in found}
        found += [item for item in added(*problems, old, new) if not (item[1].startswith("DeprecatedApi") and item[0] in seen)]
    return sorted(set(found))


def report(changes, studio_id=None):
    """Text for the edit's answer; `changes` maps script path to its text before the edits."""
    from features import sync  # features needs this module's callers, so it loads late

    out, types = [], None
    tools, note = typecheck.ready()
    if tools:
        root, index, *_ = sync(studio_id)
        types = (tools, *game_tree(root, index, studio_id))
    pairs = {path: (old, fetch_string(f"src({json.dumps(path)})", studio_id) or "") for path, old in changes.items()}
    problems = typed(pairs, types)
    for path, (old, new) in pairs.items():
        rows = compare(path, old, new, None, problems.get(path))
        out += [f"{path}:{line}  {message[:170]}" for line, message in rows[:SHOWN]]
        if len(rows) > SHOWN:
            out.append(f"{path}: {len(rows) - SHOWN} more")
    return note + ("\n[new in this edit, fix what is real:]\n" + "\n".join(out) if out else "")
