"""Reads parts of several scripts, or everything about a topic, in one call from the local mirror; lines already shown are skipped."""

import json
import math
import os
import re
import threading
import time

import features
from core import DATA, config, text_result, write_json
from quality import block_end

SHOWN = os.path.join(DATA, "shown.json")
FORGET = 45 * 60
owner = ""  # the MCP server sets this, so one chat never skips what only another chat has seen
lock = threading.Lock()
LONG_LINE = 400
TOPIC_LINES = 260
WHOLE = 60
TOP_ROWS = 4
FUNCTIONS = (
    re.compile(r"^(\s*)local function ([\w]+)"),
    re.compile(r"^(\s*)function ([\w.:]+)"),
    re.compile(r"^(\s*)(?:local )?([\w.]+)(?:\s*:[^=]+)? = function\b"),
)


def functions(lines):
    """[name, first, last] of every named function, counted from 1."""
    found = []
    for row, line in enumerate(lines):
        for pattern in FUNCTIONS:
            match = pattern.match(line)
            if match:
                one_line = re.search(r"\bend[\s,)]*$", line)
                found.append((match.group(2), row + 1, (row if one_line else block_end(lines, row, match.group(1))) + 1))
                break
    return found


def find_script(name, paths):
    """The one script path meant by a full path, an ending or a bare name; "" when there is none."""
    for test in (lambda p: p == name, lambda p: p.endswith("." + name), lambda p: p.lower().endswith("." + name.lower())):
        hits = sorted(p for p in paths if test(p))
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise LookupError(f"{name} could be: " + ", ".join(hits[:8]))
    return ""


def outline(lines):
    return "\n".join(f"{first}-{last} {name}" for name, first, last in functions(lines))


def parts_of(item, sources):
    """Turns one request into (path, title, first, last) rows; first is None for text that is ready to print."""
    ranged = re.fullmatch(r"(.+):(\d+)(?:-(\d+))?", item)
    text = None if ranged else re.fullmatch(r"([^~]+)~(.+)", item, re.S)
    name = ranged.group(1) if ranged else text.group(1) if text else item
    path, wanted = find_script(name, sources), None
    if not path and not ranged and not text and "." in name:
        head, wanted = name.rsplit(".", 1)
        path = find_script(head, sources)
    if not path:
        raise LookupError(f"no script {name}")
    lines = sources[path].split("\n")
    if ranged:
        first = int(ranged.group(2))
        return [(path, "", first, min(int(ranged.group(3) or first), len(lines)))]
    if text:
        named = functions(lines)
        rows = []
        for row, line in enumerate(lines, start=1):
            if text.group(2).lower() in line.lower():
                inside = [n for n, first, last in named if first <= row <= last]
                rows.append(f"{row} [{inside[-1] if inside else 'top'}] {line.strip()[:200]}")
        return [(path, "\n".join(rows) or "(no match)", None, None)]
    if not wanted:
        return [(path, f"{len(lines)} lines\n" + outline(lines), None, None)]
    hits = [(path, n, first, last) for n, first, last in functions(lines) if re.split(r"[.:]", n)[-1] == wanted]
    if not hits:
        near = sorted({re.split(r"[.:]", n)[-1] for n, *_ in functions(lines)}, key=lambda n: (wanted.lower() not in n.lower(), n))
        raise LookupError(f"no function {wanted} in {path}; there are: {', '.join(near[:12])}")
    return hits


def load_shown():
    try:
        with open(SHOWN, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return {key: row for key, row in data.items() if time.time() - row["at"] < FORGET}


def fresh(ranges, first, last):
    """The parts of first..last that were not shown yet, as [start, end] rows. Gaps under 3 lines are shown again."""
    left, row = [], first
    for start, end in sorted(ranges):
        if end < row or start > last:
            continue
        if start > row:
            left.append([row, start - 1])
        row = max(row, end + 1)
    if row <= last:
        left.append([row, last])
    joined = []
    for part in left:
        if joined and part[0] - joined[-1][1] <= 3:
            joined[-1][1] = part[1]
        else:
            joined.append(part)
    return joined


def topic_parts(words, sources, budget=TOPIC_LINES):
    """Finds the code about some words in all scripts: ((path, first, last) best first, names of what did not fit)."""
    words = [w.lower() for w in words]
    ignored = config().get("ignore") or []
    places = []
    spread = dict.fromkeys(words, 0)
    for path, source in sources.items():
        low = source.lower()
        present = [w for w in words if w in low]
        if not present or any(part in path for part in ignored):
            continue
        for word in present:
            spread[word] += 1
        lines, groups = source.split("\n"), {}
        named = functions(lines)
        for row, line in enumerate(low.split("\n"), start=1):
            found = [w for w in present if w in line]
            if not found:
                continue
            inside = [f for f in named if f[1] <= row <= f[2]]
            home = tuple(inside[-1]) if inside else ("top", 0, 0)
            group = groups.setdefault(home, {"rows": [], "words": {}})
            group["rows"].append((row, found))
            for word in found:
                group["words"][word] = group["words"].get(word, 0) + 1
        places.extend((path, home, group, len(lines)) for home, group in groups.items())

    weight = {word: math.log(1 + len(sources) / max(1, count)) for word, count in spread.items()}
    few = max(5, len(sources) // 50)
    rare = [word for word in words if spread[word] and (spread[word] <= few or weight[word] >= 0.6 * max(weight[w] for w in words if spread[w]))]

    def score(place):
        path, (name, first, last), group, _ = place
        value = sum((1 + 0.5 * math.log(count)) * weight[word] ** 2 for word, count in group["words"].items())
        value += sum(weight[word] ** 2 for word in words if word in name.lower()) + sum(weight[word] / 2 for word in words if word in path.lower())
        return (1 + 0.25 * len(group["words"])) * value / (1 if name != "top" else 2)

    shown, rest = [], []
    for path, (name, first, last), group, total in sorted(places, key=score, reverse=True):
        rows = [row for row, found in group["rows"] if any(word in rare for word in found)]
        if not rows and not any(word in name.lower() for word in rare):
            continue
        rows = rows or [row for row, _ in group["rows"]]
        if name == "top":
            best = sorted((-len(found), row) for row, found in group["rows"] if row in rows)
            rows = sorted(row for _, row in best[:TOP_ROWS])
        if name != "top" and last - first < WHOLE:
            parts = [[first, last]]
        else:
            around, parts = (6, []) if name != "top" else (0, [])
            low, high = (first, last) if name != "top" else (1, total)
            for row in rows:
                start, end = max(low, row - around), min(high, row + around)
                if parts and start <= parts[-1][1] + 2:
                    parts[-1][1] = end
                else:
                    parts.append([start, end])
        size = sum(end - start + 1 for start, end in parts)
        if size > budget:
            rest.append(f"{path}.{name}" if name != "top" else f"{path}:{rows[0]}")
            continue
        budget -= size
        shown.extend((path, start, end) for start, end in parts)
    return shown, rest


def tool_read(arguments):
    items = arguments.get("items") or []
    if not items:
        return text_result("read needs items", True)
    root, index, *_ = features.sync(arguments.get("studio_id"))
    sources = {}
    for key, info in index.items():
        with open(os.path.join(root, key), encoding="utf-8", newline="") as handle:
            sources[info["path"]] = handle.read().replace("\r\n", "\n")
    digests = {info["path"]: info["hash"] for info in index.values()}
    shown, out, failed, last_path, touched = load_shown(), [], 0, "", set()
    for item in items:
        rest = []
        try:
            if item.startswith("?"):
                found, rest = topic_parts(item[1:].split(), sources, int(arguments.get("lines", TOPIC_LINES)))
                rows = [(path, "", first, last) for path, first, last in found]
                if not rows and not rest:
                    raise LookupError(f"nothing about {item[1:]}")
            else:
                rows = parts_of(item, sources)
        except LookupError as problem:
            out.append(f"== {problem}")
            failed += 1
            continue
        for path, title, first, last in rows:
            if first is None:
                out.append(f"== {path}\n{title}")
                continue
            key = owner + root + "|" + path
            before = shown.get(key)
            if not before or before["hash"] != digests[path]:
                before = {"hash": digests[path], "ranges": []}
            new = [[first, last]] if arguments.get("again") else fresh(before["ranges"], first, last)
            if not new:
                out.append(f"== {path}:{first}-{last} unchanged, already shown (again=true shows it)")
                continue
            before["ranges"].append([first, last])
            before["at"] = time.time()
            shown[key] = before
            touched.add(key)
            source = sources[path].split("\n")
            for start, end in new:
                lines = [line if len(line) <= LONG_LINE else line[:LONG_LINE] + " ...[cut]" for line in source[start - 1 : end]]
                out.append(f"== {path if path != last_path else ''}:{start}-{end}\n" + "\n".join(lines))
                last_path = path
            if new != [[first, last]]:
                out.append(f"(rest of {first}-{last} already shown)")
        if rest:
            out.append(f"also ({len(rest)}): " + ", ".join(rest[:25]))
    with lock:
        write_json(SHOWN, {**load_shown(), **{key: shown[key] for key in touched}})
    return text_result("\n".join(out), failed == len(items), int(arguments.get("max_chars", 30000)))
