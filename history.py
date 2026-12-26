"""Undo and the change log: every edit() saves the script's previous text on this PC."""

import json
import os
import threading
import time

from core import DATA, fetch_string, long_string, place_key, run_luau, send_string, text_result

lock = threading.Lock()
session = []


def log_path(place):
    folder = os.path.join(DATA, "undo", place)
    os.makedirs(folder, exist_ok=True)
    return folder, os.path.join(folder, "changes.jsonl")


def record(edits, studio_id=None):
    """Saves the old text of each edit to disk and appends it to the change log; returns each script's text before its first edit."""
    first = {}
    if not edits:
        return first
    place = place_key(studio_id)
    folder, index = log_path(place)
    for edit in edits:
        old = fetch_string(f"_G.__slUndo and _G.__slUndo[{json.dumps(edit['id'])}] and _G.__slUndo[{json.dumps(edit['id'])}].old", studio_id)
        file = os.path.join(folder, f"{time.strftime('%Y%m%d-%H%M%S')}_{edit['id'][:8]}.luau")
        first.setdefault(edit["path"], old or "")
        if old is not None:
            with open(file, "w", encoding="utf-8", newline="") as handle:
                handle.write(old)
        entry = {"id": edit["id"], "time": time.strftime("%Y-%m-%d %H:%M:%S"), "path": edit["path"], "before": edit["before"], "after": edit["after"], "hash": edit.get("hash"), "file": file if old is not None else None, "place": place, "undone": False}
        with lock:
            session.append(entry)
            with open(index, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
    return first


def load_entries(place):
    _, index = log_path(place)
    if not os.path.exists(index):
        return []
    entries = {}
    order = []
    with open(index, encoding="utf-8") as handle:
        rows = handle.readlines()
    for line in rows:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry["id"] not in entries:
            order.append(entry["id"])
        entries[entry["id"]] = entry
    return [entries[i] for i in order]


def save_entry(entry):
    _, index = log_path(entry["place"])
    with open(index, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


def tool_changes(arguments):
    place = place_key(arguments.get("studio_id"))
    entries = load_entries(place)
    if not arguments.get("all"):
        ids = {e["id"] for e in session}
        entries = [e for e in entries if e["id"] in ids]
    if not entries:
        return text_result("No edits recorded" + ("" if arguments.get("all") else " this session (all=true for earlier ones)") + ".")
    last = int(arguments.get("last", 30))
    rows = [f"{e['id'][:8]}  {e['time'][11:]}  {e['path']}  {e['before']}->{e['after']} chars{'  (undone)' if e.get('undone') else ''}" for e in entries[-last:]]
    return text_result(f"{len(entries)} edit(s), newest last:\n" + "\n".join(rows))


def tool_undo(arguments):
    studio_id = arguments.get("studio_id")
    place = place_key(studio_id)
    entries = [e for e in load_entries(place) if not e.get("undone")]
    if not entries:
        return text_result("Nothing to undo.", True)
    if arguments.get("id"):
        targets = [e for e in entries if e["id"].startswith(arguments["id"])]
        if not targets:
            return text_result(f"No un-undone edit with id {arguments['id']}.", True)
    else:
        targets = list(reversed(entries))[: int(arguments.get("steps", 1))]
    out = []
    for entry in targets:
        position = entries.index(entry)
        later = [e for e in entries[position + 1 :] if e["path"] == entry["path"] and e not in targets]
        if later and not arguments.get("force"):
            out.append(f"skipped {entry['path']}: {len(later)} later edit(s) to it would be lost; undo those first or pass force=true")
            continue
        guard = "" if arguments.get("force") or not entry.get("hash") else (
            f"do local s = path({json.dumps(entry['path'])}) if s and hash(s.Source) ~= {json.dumps(entry['hash'])} then return 'changed since that edit, by hand or by someone else; force=true throws those changes away' end end\n")
        restored = run_luau(
            f"""{guard}local u = _G.__slUndo and _G.__slUndo[{json.dumps(entry['id'])}]
if not u then return "missing" end
local inst = u.inst
if not inst or not inst.Parent then inst = path(u.path) end
if not inst then return "script gone" end
ScriptEditorService:UpdateSourceAsync(inst, function() return u.old end)
return "ok\"""",
            studio_id=studio_id,
        )
        status = restored[1].strip()
        if status == "missing" and entry.get("file") and os.path.exists(entry["file"]):
            with open(entry["file"], encoding="utf-8", newline="") as handle:
                old = handle.read()
            value = send_string(f"undo_{entry['id']}", old, studio_id) if len(old) > 50000 else long_string(old)
            restored = run_luau(
                f"""{guard}local inst = path({json.dumps(entry['path'])})
if not inst then return "script gone" end
local text = {value}
ScriptEditorService:UpdateSourceAsync(inst, function() return text end)
return "ok\"""",
                studio_id=studio_id,
            )
            status = restored[1].strip()
        if status == "ok":
            entry["undone"] = True
            save_entry(entry)
            out.append(f"restored {entry['path']} to before edit {entry['id'][:8]}")
        else:
            out.append(f"could not undo {entry['path']}: {status}")
    return text_result("\n".join(out), not any(line.startswith("restored") for line in out))
