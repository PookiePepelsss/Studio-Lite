"""Console, screenshots, one-call play tests, pre-publish checks, script sync/search, mesh optimizing and model import."""

import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
import zlib

import extras
import glb
import history
import names
import play
from core import DATA, HERE, clean, collapse_runs, config, fetch_string, fold_paths, long_string, place_key, renumber, run_json, run_luau, studio, text_of, text_result, write_json

CHECK = open(os.path.join(HERE, "check.luau"), encoding="utf-8").read()
QEM = open(os.path.join(HERE, "qem.luau"), encoding="utf-8").read()

# Console -------------------------------------------------------------------------------------

console_seen = {}
STACK_NOISE = re.compile(r"^(Stack Begin|Stack End|Script '[^']*', Line \d+.*|line \d+)$")


def console_lines(studio_id=None):
    result = studio.call("get_console_output", {}, studio_id)
    return renumber(clean(text_of(result))).splitlines(), result


def unseen(key, lines):
    previous = console_seen.get(key)
    console_seen[key] = lines
    if not previous:
        return lines, False
    if lines[: len(previous)] == previous:
        return lines[len(previous):], True
    tail = previous[-3:]
    for start in range(len(lines) - len(tail), -1, -1):
        if lines[start : start + len(tail)] == tail:
            return lines[start + len(tail):], True
    return lines, False


def summarize_console(lines, arguments):
    if not arguments.get("keep_stack"):
        lines = [line for line in lines if not STACK_NOISE.match(line.strip())]
    if arguments.get("filter"):
        needle = arguments["filter"].lower()
        lines = [line for line in lines if needle in line.lower()]
    if arguments.get("errors_only"):
        lines = [line for line in lines if re.search(r"error|exception|failed|warn", line, re.I)]
    counts, order = {}, []
    for line in lines:
        if line not in counts:
            order.append(line)
            counts[line] = 0
        counts[line] += 1
    collapsed = [line if counts[line] == 1 else f"{line}  (x{counts[line]})" for line in order]
    last = int(arguments.get("last", 80))
    return lines, order, collapsed[-last:], len(collapsed)


PLACE_IN_CODE = re.compile(r"((?:[\w ()-]+\.)+[\w ()-]+):(\d+)")


def code_near(lines, studio_id, most=3):
    """The script lines that errors in the console point at, so nobody has to look them up."""
    wanted = []
    for line in lines:
        for match in PLACE_IN_CODE.finditer(line):
            spot = (match.group(1).strip(), int(match.group(2)))
            if spot not in wanted:
                wanted.append(spot)
    out = []
    for path, number in wanted[: most * 2]:
        ok, text, _ = run_luau(f"local s = path({long_string(path)}) if not s or not s:IsA('LuaSourceContainer') then return '' end return lines(s, {max(1, number - 1)}, {number + 1})", studio_id=studio_id)
        if ok and text.strip():
            out.append(path + "\n" + "\n".join(" " + row[:150] for row in text.split("\n")))
        if len(out) >= most:
            break
    return "\ncode:\n" + "\n".join(out) if out else ""


def tool_console(arguments):
    studio_id = studio.pick(arguments.get("studio_id"))
    lines, result = console_lines(studio_id)
    fresh, partial = unseen(studio_id, lines)
    if not arguments.get("all"):
        lines = fresh
    lines, order, shown, total = summarize_console(lines, arguments)
    scope = "new since last read" if partial and not arguments.get("all") else "whole log"
    header = f"{len(lines)} lines ({scope}), {len(order)} distinct" + (f", showing last {len(shown)}" if len(shown) < total else "")
    return text_result(header + "\n" + "\n".join(shown) + code_near(shown, studio_id), result.get("isError"), 0)


# One-call play test --------------------------------------------------------------------------


def tool_test(arguments):
    studio_id = studio.pick(arguments.get("studio_id"))
    running = play.mode(studio_id) != "Edit"
    if running and arguments.get("save"):
        return text_result("save needs a fresh Play: the one that is running already uses the real saves. Stop it first.", True)
    if running and not arguments.get("take_over"):
        return text_result("Play is already running, maybe the user is testing. Ask them, or take_over=true if you started it.", True)
    report, pictures, failed = [], [], False
    console_seen[studio_id] = console_lines(studio_id)[0]
    until = arguments.get("until")
    session = play.Session(arguments.get("save"), studio_id, 0 if until else float(arguments.get("wait", 3)), float(arguments.get("ready_timeout", 45)))
    if not running:
        try:
            session.__enter__()
        except RuntimeError as problem:
            return text_result(str(problem), True)
        report.append("Play started, player joined." + (f" Saves go to {session.save}." if session.save else ""))
    try:
        if until:
            code = f"local t = os.clock() while os.clock() - t < {float(arguments.get('wait', 20))} do local ok, v = pcall(function() return {until} end) if ok and v then return 'met' end task.wait(0.1) end return 'not met'"
            report.append("[until] " + run_luau(code, datamodel="Server", studio_id=studio_id)[1].strip())
        for key, model in (("server", "Server"), ("client", "Client")):
            if arguments.get(key):
                if re.search(r"\bmod\s*\(|\bme\b", arguments[key]):  # these exist only inside the game itself
                    ok, text = extras.run_live(arguments[key], model, studio_id, float(arguments.get("timeout", 30)))
                else:
                    ok, text, _ = run_luau(arguments[key], datamodel=model, studio_id=studio_id)
                failed = failed or not ok
                report.append(f"[{key}{'' if ok else ' ERROR'}] {text}")
        if arguments.get("press"):
            pressed = extras.tool_press({"do": arguments["press"], "studio_id": studio_id})
            failed = failed or bool(pressed.get("isError"))
            report.append(f"[press{' ERROR' if pressed.get('isError') else ''}] " + text_of(pressed))
        if arguments.get("after"):
            time.sleep(float(arguments["after"]))
        if arguments.get("shots"):
            try:
                pictures = extras.tool_shot({"studio_id": studio_id, "views": arguments["shots"], "me": True, "width": arguments.get("width", 400)})["content"]
            except Exception as error:
                report.append(f"[shots ERROR] {error}")
        fresh, _ = unseen(studio_id, console_lines(studio_id)[0])
        fresh, order, shown, total = summarize_console(fresh, {"errors_only": arguments.get("errors_only"), "filter": arguments.get("filter"), "last": arguments.get("console_lines", 40)})
        report.append(f"[console] {len(fresh)} new lines, {len(order)} distinct" + (f", last {len(shown)}" if len(shown) < total else "") + (":\n" + "\n".join(shown) + code_near(shown, studio_id) if shown else ""))
    except Exception as error:
        failed = True
        report.append(f"[ERROR] {error}")
    finally:
        if not arguments.get("keep_playing"):
            problem = play.stop(studio_id)
            failed = failed or bool(problem)
            report.append(problem or "Play stopped." + (" Test save deleted." if session.save else ""))
    result = text_result("\n".join(report), failed, int(arguments.get("max_chars", 8000)))
    result["content"].extend(pictures)
    return result


# Pre-publish check ---------------------------------------------------------------------------


def tool_check(arguments):
    settings = config()
    studio_id = arguments.get("studio_id")
    paths = arguments.get("paths")
    if not paths and not arguments.get("root"):
        place = place_key(studio_id)
        session_ids = {e["id"] for e in history.session}
        paths = sorted({e["path"] for e in history.load_entries(place) if e["id"] in session_ids and not e.get("undone")})
        if not paths:
            return text_result("Nothing edited this session. Pass paths=[...] or root=\"ServerScriptService\" (or root=\"game\") to check scripts.", True)
    options = {
        "paths": paths or [],
        "root": None if arguments.get("root") in (None, "game") else arguments.get("root"),
        "require_strict": settings.get("require_strict", True),
        "no_comments": settings.get("no_comments", False),
        "gui_allowlist": settings.get("gui_allowlist"),
    }
    code = f"local __slCheckOptions = {long_string(json.dumps(options))}\n{CHECK}"
    ok, text, _ = run_luau(code, studio_id=studio_id)
    if ok:
        root, index, *_ = sync(studio_id)
        inside = tuple(paths or ([arguments["root"]] if arguments.get("root") not in (None, "game") else []))
        unknown = []
        for key, info in index.items():
            if not inside or info["path"] in inside or info["path"].startswith(tuple(p + "." for p in inside)):
                with open(os.path.join(root, key), encoding="utf-8") as handle:
                    source = handle.read()
                for line, name in names.undeclared(source):
                    unknown.append(f"{info['path']}:{line}  unknown name {name}")
        if unknown:
            text = f"{len(unknown)} unknown name(s):\n" + "\n".join(unknown[:60]) + "\n" + text
    return text_result(text, not ok, int(arguments.get("max_chars", 8000)))


# Script sync and search ----------------------------------------------------------------------

LIST_PAGE = (
    "local list = scripts() local out = {{}} for i = {first}, math.min(#list, {last}) do local s = list[i] "
    "local ok, t = pcall(function() return s.Source end) out[#out + 1] = {{ i, s:GetFullName(), s.ClassName, ok and hash(t) or '', ok and #t or 0 }} end "
    "return j({{ total = #list, rows = out }})"
)
BATCH_CHARS = 30000


sync_lock = threading.Lock()


def safe_name(path):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", path)
    return name if len(name) <= 160 else f"{name[:150]}~{zlib.crc32(name.encode()):08x}"  # Windows refuses very long file names


def load_index(root):
    """The mirror's list of scripts; empty when it is missing or broken, so everything is fetched again."""
    try:
        with open(os.path.join(root, "_index.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def sync(studio_id=None):
    with sync_lock:  # two tools at once would write the same files
        return sync_now(studio_id)


def sync_now(studio_id):
    place = place_key(studio_id)
    root = os.path.join(DATA, "sync", place)
    os.makedirs(root, exist_ok=True)
    index_path = os.path.join(root, "_index.json")
    index = load_index(root)
    listing = []
    first = 1
    while True:
        page = run_json(LIST_PAGE.format(first=first, last=first + 299), studio_id)
        listing.extend(page["rows"])
        first += 300
        if first > page["total"]:
            break
    seen, fetched, used = set(), 0, {}
    stale = []
    for position, full, cls, digest, length in listing:
        if not digest:
            continue
        name = safe_name(full)
        same = name.lower()  # Windows and Mac see Shop and shop as one file
        used[same] = used.get(same, 0) + 1
        key = name + ("" if used[same] == 1 else f"~{used[same]}") + ".luau"
        seen.add(key)
        if index.get(key, {}).get("hash") != digest or not os.path.exists(os.path.join(root, key)):
            stale.append((position, key, full, cls, digest, length))

    def save(key, full, cls, digest, source):
        with open(os.path.join(root, key), "w", encoding="utf-8", newline="") as handle:
            handle.write(source)
        index[key] = {"path": full, "class": cls, "hash": digest}

    small = [item for item in stale if item[5] <= BATCH_CHARS]
    for item in stale:
        if item[5] > BATCH_CHARS:
            source = fetch_string(f"scripts()[{item[0]}].Source", studio_id, chunk=BATCH_CHARS)
            if source is not None:
                save(item[1], item[2], item[3], item[4], source)
                fetched += 1
    group, group_size = [], 0
    for item in small + [None]:
        if item is not None and group_size + item[5] <= BATCH_CHARS:
            group.append(item)
            group_size += item[5]
            continue
        if group:
            wanted = "{" + ",".join(str(p[0]) for p in group) + "}"
            sources = run_json(f"local list = scripts() local out = {{}} for _, i in {wanted} do local s = list[i] out[#out + 1] = s and {{ s:GetFullName(), s.Source }} or false end return j(out)", studio_id)
            for (position, key, full, cls, digest, _), source in zip(group, sources):
                if source and source[0] == full:  # scripts can come and go in between
                    save(key, full, cls, digest, source[1])
                    fetched += 1
        group, group_size = ([item], item[5]) if item is not None else ([], 0)
    removed = 0
    for key in list(index):
        if key not in seen:
            try:
                os.remove(os.path.join(root, key))
            except OSError:
                pass
            del index[key]
            removed += 1
    write_json(index_path, index)
    return root, index, len(listing), fetched, removed


def tool_sync(arguments):
    root, _, total, fetched, removed = sync(arguments.get("studio_id"))
    return text_result(f"{total} scripts mirrored to {root} ({fetched} updated, {removed} removed).")


def tool_search(arguments):
    pattern = arguments.get("pattern", "")
    if not pattern:
        return text_result("search needs pattern", True)
    if arguments.get("sync", True):
        root, index, *_ = sync(arguments.get("studio_id"))
    else:
        root = os.path.join(DATA, "sync", place_key(arguments.get("studio_id")))
        index = load_index(root)
    regex = re.compile(pattern if arguments.get("regex") else re.escape(pattern), 0 if arguments.get("case") else re.I)
    limit = int(arguments.get("limit", 60))
    width = int(arguments.get("width", 140))
    within = arguments.get("within")
    hits = []
    for key, info in sorted(index.items(), key=lambda kv: kv[1]["path"]):
        if within and not info["path"].startswith(within):
            continue
        try:
            with open(os.path.join(root, key), encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if not regex.search(text):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                hits.append(f"{info['path']}:{number} {line.strip()[:width]}")
                if len(hits) >= limit:
                    return text_result(fold_paths("\n".join(hits)) + f"\n(limit {limit} reached)")
    return text_result(fold_paths("\n".join(hits)) if hits else "(no matches)")


# Mesh optimizer ------------------------------------------------------------------------------


def creator_fields():
    settings = config()
    if settings.get("group_id"):
        return f", CreatorId = {int(settings['group_id'])}, CreatorType = Enum.AssetCreatorType.Group"
    if settings.get("user_id"):
        return f", CreatorId = {int(settings['user_id'])}, CreatorType = Enum.AssetCreatorType.User"
    return ""


def tool_optimize(arguments):
    part = arguments.get("part")
    if not part:
        return text_result("optimize needs part (a MeshPart path)", True)
    target = int(arguments.get("target", 0))
    max_error = float(arguments.get("max_error", 0.0015))
    crease = float(arguments.get("crease", 40))
    dry = "true" if arguments.get("dry_run") else "false"
    everywhere = "true" if arguments.get("same_mesh_everywhere", True) else "false"
    code = f"""{QEM}
local part = path({json.dumps(part)})
assert(part and part:IsA("MeshPart"), "not a MeshPart: {part}")
local meshId = part.MeshId
local P, F, size = QEM.load(meshId)
local before = #F
local orig = table.clone(P)
local target = {target if target > 0 else 'math.floor(before / 2)'}
local P2, F2 = QEM.simplify(P, F, target, {max_error}, size)
local dev = QEM.maxDev(orig, P2, F2, size)
local summary = ("%d -> %d triangles (%.0f%% fewer), worst surface shift %.3f%% of the size"):format(before, #F2, 100 * (1 - #F2 / before), dev * 100)
if {dry} then return "dry run: " .. summary end
if #F2 >= before then return "no reduction possible within the error limit: " .. summary end
local em = QEM.build(P2, F2, {crease})
local ok, result, id = pcall(function() return game:GetService("AssetService"):CreateAssetAsync(em, Enum.AssetType.Mesh, {{ Name = part.Name .. "_opt", Description = "optimized"{creator_fields()} }}) end)
em:Destroy()
if not ok or result ~= Enum.CreateAssetResult.Success then return "upload failed: " .. tostring(ok and result or result) end
local fresh = game:GetService("AssetService"):CreateMeshPartAsync(Content.fromUri("rbxassetid://" .. id))
local targets = {{}}
if {everywhere} then
	for _, d in game:GetDescendants() do if d:IsA("MeshPart") and d.MeshId == meshId then targets[#targets + 1] = d end end
else
	targets = {{ part }}
end
local doubleSided = 0
for _, t in targets do
	local s, c, f = t.Size, t.CFrame, t.CollisionFidelity
	if t.DoubleSided then doubleSided += 1 end
	t:ApplyMesh(fresh)
	t.Size, t.CFrame = s, c
	pcall(function() t.CollisionFidelity = f end)
end
return summary .. ("; new mesh rbxassetid://%d applied to %d part(s)"):format(id, #targets) .. (doubleSided > 0 and ("; %d were double-sided and may need that switched on again by hand"):format(doubleSided) or "")
"""
    ok, text, _ = run_luau(code, studio_id=arguments.get("studio_id"))
    return text_result(text, not ok)


# Model import --------------------------------------------------------------------------------


def find_model_folder(source):
    if os.path.isdir(source):
        candidates = [source]
        for root, dirs, files in os.walk(source):
            if "__MACOSX" in root:
                continue
            if any(f.lower().endswith(".obj") for f in files):
                return root, None
        return candidates[0], None
    if zipfile.is_zipfile(source):
        temp = tempfile.mkdtemp(prefix="studio-lite-import-")
        with zipfile.ZipFile(source) as archive:
            for member in archive.namelist():
                if "__MACOSX" in member or member.startswith("/") or ".." in member.replace("\\", "/").split("/"):
                    continue
                archive.extract(member, temp)
        for root, dirs, files in os.walk(temp):
            if any(f.lower().endswith(".obj") for f in files):
                return root, temp
        return temp, temp
    raise RuntimeError(f"not a folder or zip: {source}")


MODEL_TYPES = {".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".fbx": "model/fbx"}


def upload_model(path, name, studio_id):
    kind = MODEL_TYPES.get(os.path.splitext(path)[1].lower())
    if not kind:
        raise RuntimeError("cannot upload " + os.path.basename(path) + ": models are .glb, .gltf or .fbx")
    settings = config()
    if settings.get("group_id"):
        creator = {"groupId": str(settings["group_id"])}
    elif settings.get("user_id"):
        creator = {"userId": str(settings["user_id"])}
    else:
        raise RuntimeError("set group_id or user_id in ~/.studio-lite/config.json so uploads have an owner")
    body = json.dumps({"request": {"assetType": "Model", "displayName": name[:50], "description": name, "creationContext": {"creator": creator}}})
    result = studio.call("open_cloud_invoke", {"method": "POST", "endpoint": "/assets/v1/assets", "body": body, "files": [{"name": "fileContent", "path": path, "contentType": kind}], "scopes": ["asset:read", "asset:write"]}, studio_id)
    text = text_of(result)
    match = re.search(r'"operationId"\s*:\s*"([^"]+)"', text)
    if not match:
        raise RuntimeError("upload failed: " + text[:400])
    operation = match.group(1)
    for _ in range(60):
        time.sleep(3)
        poll = text_of(studio.call("open_cloud_invoke", {"method": "GET", "endpoint": f"/assets/v1/operations/{operation}", "scopes": ["asset:read"]}, studio_id))
        if '"done":true' in poll.replace(" ", ""):
            asset = re.search(r'"assetId"\s*:\s*"?(\d+)', poll)
            if not asset:
                raise RuntimeError("upload finished without an asset id: " + poll[:400])
            if "Rejected" in poll:
                raise RuntimeError("upload was rejected by moderation: " + poll[:300])
            return asset.group(1)
    raise RuntimeError("upload did not finish within 3 minutes")


def tool_import_model(arguments):
    source = arguments.get("source")
    block = arguments.get("block")
    if not source or not block:
        return text_result("import_model needs source (zip or folder) and block (e.g. ReplicatedStorage.Blocks.stonecutter)", True)
    studio_id = studio.pick(arguments.get("studio_id"))
    folder, temp = find_model_folder(source)
    try:
        groups, colours = glb.read_folder(folder)
        if not groups:
            return text_result(f"no .obj meshes found in {source}", True)
        low, high = glb.bounds(groups)
        old = run_json(
            f"""local block = path({json.dumps(block)})
assert(block, "block not found: {block}")
local root = block:FindFirstChild("Root") or block.PrimaryPart or block
local frame = root:IsA("BasePart") and root.CFrame or block:GetPivot()
local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
local n = 0
for _, d in block:GetDescendants() do
	if d:IsA("BasePart") and d.Transparency < 1 and d ~= root then
		n += 1
		local half = d.Size / 2
		for _, sx in {{-1, 1}} do for _, sy in {{-1, 1}} do for _, sz in {{-1, 1}} do
			local c = frame:PointToObjectSpace((d.CFrame * CFrame.new(half.X * sx, half.Y * sy, half.Z * sz)).Position)
			low = low:Min(c) high = high:Max(c)
		end end end
	end
end
assert(n > 0, "the block has no visible parts to measure")
return j({{ low = {{ low.X, low.Y, low.Z }}, high = {{ high.X, high.Y, high.Z }} }})""",
            studio_id,
        )
        old_size = [old["high"][k] - old["low"][k] for k in range(3)]
        model_width = max(high[0] - low[0], 1e-9)
        scale = old_size[0] / model_width
        name = arguments.get("name") or os.path.splitext(os.path.basename(source.rstrip("/\\")))[0]
        downloads = os.path.join(os.path.expanduser("~"), "Downloads")
        upload_path = os.path.join(downloads if os.path.isdir(downloads) else tempfile.gettempdir(), f"studio-lite-{safe_name(name)}.glb")
        triangles = glb.write_glb(groups, colours, scale, upload_path)
        try:
            asset = upload_model(upload_path, name, studio_id)
        finally:
            if not arguments.get("keep_glb"):
                try:
                    os.remove(upload_path)
                except OSError:
                    pass
        inserted = studio.call("insert_asset", {"assetId": int(asset), "assetName": "_slImport", "assetType": "Model", "parentPath": "game.ServerStorage"}, studio_id)
        if inserted.get("isError"):
            return text_result("uploaded as " + asset + " but insert failed: " + text_of(inserted)[:300], True)
        fit = arguments.get("fit", "size")
        options = {
            "block": block,
            "colours": colours,
            "fit": fit,
            "yaw": float(arguments.get("yaw", 0)),
            "shadow_below": float(arguments.get("shadow_below", 1.5)),
            "solid": arguments.get("solid") or [],
            "copy": arguments.get("copy"),
            "keep_old": bool(arguments.get("keep_old")),
        }
        code = f"""local o = HttpService:JSONDecode({long_string(json.dumps(options))})
local imp = game:GetService("ServerStorage"):FindFirstChild("_slImport")
assert(imp, "inserted model not found")
local block = path(o.block)
local root = block:FindFirstChild("Root") or block.PrimaryPart or block
local frame = root:IsA("BasePart") and root.CFrame or block:GetPivot()
local parts = {{}}
for _, d in imp:GetDescendants() do if d:IsA("MeshPart") then parts[#parts + 1] = d end end
assert(#parts > 0, "imported model has no MeshParts")
local ref = parts[1].CFrame.Rotation
local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
for _, p in parts do
	local half = p.Size / 2
	for _, sx in {{-1, 1}} do for _, sy in {{-1, 1}} do for _, sz in {{-1, 1}} do
		local c = ref:PointToObjectSpace((p.CFrame * CFrame.new(half.X * sx, half.Y * sy, half.Z * sz)).Position)
		low = low:Min(c) high = high:Max(c)
	end end end
end
local size = high - low
local oldLow, oldHigh = Vector3.one * math.huge, -Vector3.one * math.huge
local oldParts = {{}}
for _, d in block:GetDescendants() do
	if d:IsA("BasePart") and d.Transparency < 1 and d ~= root then
		local half = d.Size / 2
		for _, sx in {{-1, 1}} do for _, sy in {{-1, 1}} do for _, sz in {{-1, 1}} do
			local c = frame:PointToObjectSpace((d.CFrame * CFrame.new(half.X * sx, half.Y * sy, half.Z * sz)).Position)
			oldLow = oldLow:Min(c) oldHigh = oldHigh:Max(c)
		end end end
		if d.Parent == root and (d:IsA("MeshPart") or d:IsA("UnionOperation")) then oldParts[#oldParts + 1] = d end
	end
end
local oldSize = oldHigh - oldLow
local k = if o.fit == "width" then Vector3.one * (oldSize.X / size.X) else Vector3.new(oldSize.X / size.X, oldSize.Y / size.Y, oldSize.Z / size.Z)
local from = ref * CFrame.new((low.X + high.X) / 2, low.Y, (low.Z + high.Z) / 2)
local to = frame * CFrame.new((oldLow.X + oldHigh.X) / 2, oldLow.Y, (oldLow.Z + oldHigh.Z) / 2) * CFrame.Angles(0, math.rad(o.yaw), 0)
local solid = {{}}
for _, n in o.solid do solid[n] = true end
local biggest, biggestSize = nil, 0
for _, p in parts do local v = p.Size.X * p.Size.Y * p.Size.Z if v > biggestSize then biggest, biggestSize = p, v end end
if #o.solid == 0 and biggest then solid[biggest.Name] = true end
local added, shadowless, solidNames = {{}}, 0, {{}}
for _, p in parts do
	local rel = from:ToObjectSpace(p.CFrame)
	local axes = rel.Rotation
	local function along(v) local w = axes:VectorToWorldSpace(v) return Vector3.new(math.abs(w.X), math.abs(w.Y), math.abs(w.Z)) end
	local sx, sy, sz = along(Vector3.xAxis), along(Vector3.yAxis), along(Vector3.zAxis)
	local c = p:Clone()
	c.Size = Vector3.new(p.Size.X * sx:Dot(k), p.Size.Y * sy:Dot(k), p.Size.Z * sz:Dot(k))
	c.CFrame = to * CFrame.new(rel.X * k.X, rel.Y * k.Y, rel.Z * k.Z) * rel.Rotation
	c.Anchored = true
	c.Material = Enum.Material.Plastic
	local colour = o.colours[p.Name]
	if colour then c.Color = Color3.new(colour[1], colour[2], colour[3]) end
	local isSolid = solid[p.Name] == true
	c.CanCollide, c.CanQuery, c.CanTouch = isSolid, isSolid, false
	pcall(function() c.CollisionFidelity = Enum.CollisionFidelity.Box end)
	c.CastShadow = math.max(c.Size.X, c.Size.Y, c.Size.Z) >= o.shadow_below
	if not c.CastShadow then shadowless += 1 end
	if isSolid then solidNames[#solidNames + 1] = p.Name end
	added[#added + 1] = c
end
local removed = {{}}
if not o.keep_old then for _, d in oldParts do removed[#removed + 1] = d.Name d:Destroy() end end
for _, c in added do c.Parent = root end
imp:Destroy()
local copyNote = ""
if o.copy then
	local old = workspace:FindFirstChild(o.copy)
	if old then old:Destroy() end
	local copy = block:Clone()
	copy.Name = o.copy
	local cam = workspace.CurrentCamera
	copy:PivotTo(CFrame.new(cam.CFrame.Position + cam.CFrame.LookVector * 14) * block:GetPivot().Rotation)
	copy.Parent = workspace
	copyNote = "; Workspace copy: " .. copy:GetFullName()
end
return ("%d parts added (old visible size %.2f x %.2f x %.2f, model scaled x%.3f/%.3f/%.3f), solid: %s, shadows off on %d small part(s), removed old: %s%s"):format(
	#added, oldSize.X, oldSize.Y, oldSize.Z, k.X, k.Y, k.Z, table.concat(solidNames, ", "), shadowless, #removed > 0 and table.concat(removed, ", ") or "none", copyNote)"""
        ok, text, _ = run_luau(code, studio_id=studio_id)
        tris = sum(triangles.values())
        header = f"Uploaded {name} as asset {asset} ({len(triangles)} materials, {tris} triangles).\n"
        return text_result(header + text + ("\nCheck the facing with shot; pass yaw=90/180/270 to turn it." if ok else ""), not ok)
    finally:
        if temp:
            shutil.rmtree(temp, ignore_errors=True)
