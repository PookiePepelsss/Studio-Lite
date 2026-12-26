"""Contact-sheet screenshots, mesh export, GLB upload and pushing edited scripts back: jobs that otherwise take many calls."""

import base64
import io
import json
import math
import os
import re
import threading
import time

import history
import quality
from core import DATA, HERE, fetch_string, long_string, place_key, run_json, run_luau, send_string, studio, text_of, text_result, write_json

# Screenshots ---------------------------------------------------------------------------------

AROUND = ((0.8, 0.45, 1.0), (-0.9, 0.45, -0.8), (1.0, 0.1, -0.7))
HALF_FOV = math.radians(35)


def model_of(studio_id):
    """The view Studio is showing: Client while playing, otherwise Edit."""
    state = text_of(studio.call("get_studio_state", {}, studio_id))
    return "Client" if re.search(r"Available DataModels:[^\n]*Client", state) else "Edit"


def picture(studio_id, model, camera=None, target=None):
    from PIL import Image

    args = {"capture_id": f"shot{int(time.time() * 1000)}", "datamodel_type": model}
    if camera is not None:
        args["camera_position"] = camera
    if target is not None:
        args["look_at_position"] = target
    result = studio.call("screen_capture", args, studio_id)
    for part in result.get("content", []):
        if part.get("type") == "image":
            return Image.open(io.BytesIO(base64.b64decode(part["data"]))).convert("RGB")
    raise RuntimeError("no picture: " + text_of(result)[:300])


def encode(image):
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82)
    return {"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(buffer.getvalue()).decode()}


def sheet(images, width, square):
    from PIL import Image

    cells = []
    for image in images:
        if square:
            side = min(image.size)
            left, top = (image.width - side) // 2, (image.height - side) // 2
            image = image.crop((left, top, left + side, top + side))
        cells.append(image.resize((width, round(image.height * width / image.width)), Image.LANCZOS))
    columns = min(3, len(cells))
    rows = -(-len(cells) // columns)
    height = max(cell.height for cell in cells)
    page = Image.new("RGB", (columns * width, rows * height))
    for index, cell in enumerate(cells):
        page.paste(cell, (index % columns * width, index // columns * height))
    return page


def views_of(arguments, studio_id, model):
    """Returns ([(camera, target)...], square cells?) in world space."""
    if arguments.get("around"):
        box = run_json(
            f"local t = path({long_string(arguments['around'])}) assert(t, 'not found') local lo, hi = Vector3.one * math.huge, -Vector3.one * math.huge "
            "for _, p in { t, unpack(t:GetDescendants()) } do if p:IsA('BasePart') and p.Transparency < 1 then "
            "local c, s = p.CFrame, p.Size / 2 local r, u, l = c.RightVector, c.UpVector, c.LookVector "
            "local e = Vector3.new(math.abs(r.X) * s.X + math.abs(u.X) * s.Y + math.abs(l.X) * s.Z, math.abs(r.Y) * s.X + math.abs(u.Y) * s.Y + math.abs(l.Y) * s.Z, math.abs(r.Z) * s.X + math.abs(u.Z) * s.Y + math.abs(l.Z) * s.Z) "
            "lo = lo:Min(c.Position - e) hi = hi:Max(c.Position + e) end end assert(lo.X < math.huge, 'nothing visible') "
            "local m, r = (lo + hi) / 2, (hi - lo).Magnitude / 2 return j({ m.X, m.Y, m.Z, r })",
            studio_id, model)
        centre, distance = box[:3], max(box[3], 0.2) / math.sin(HALF_FOV) * 1.02
        found = []
        for direction in AROUND:
            length = math.sqrt(sum(v * v for v in direction))
            found.append(([centre[i] + direction[i] / length * distance for i in range(3)], centre))
        return found, True
    if any(len(v) != 6 for v in arguments.get("views") or []):
        raise ValueError("each view is 6 numbers: camera x y z, target x y z")
    views = [(v[:3], v[3:6]) for v in arguments.get("views") or []]
    if views and arguments.get("me"):
        flat = "{" + ",".join("{" + ",".join(str(float(n)) for n in c + t) + "}" for c, t in views) + "}"
        rows = run_json(
            "local r = game:GetService('Players').LocalPlayer.Character:GetPivot() local o = {} "
            f"for i, v in {flat} do local a, b = r * Vector3.new(v[1], v[2], v[3]), r * Vector3.new(v[4], v[5], v[6]) o[i] = {{ a.X, a.Y, a.Z, b.X, b.Y, b.Z }} end return j(o)",
            studio_id, "Client")
        views = [(row[:3], row[3:]) for row in rows]
    return views, False


last_seen = {}


def changes_only(images, arguments, model):
    """Crops every picture to the part that differs from the last picture of the same view; drops equal ones."""
    from PIL import ImageChops, ImageFilter

    key = model + json.dumps({k: v for k, v in arguments.items() if k in ("around", "views", "me", "camera", "target", "crop")}, sort_keys=True)
    before, last_seen[key] = last_seen.get(key), images
    if not arguments.get("changed") or not before or len(before) != len(images):
        return images
    out = []
    for old, new in zip(before, images):
        if old.size != new.size:
            out.append(new)
            continue
        small = (new.width // 4, new.height // 4)
        spots = ImageChops.difference(old.resize(small), new.resize(small)).convert("L").filter(ImageFilter.MedianFilter(3)).point(lambda v: 255 if v > 24 else 0)
        box = spots.getbbox()
        if box:
            left, top = max(0, box[0] - 12), max(0, box[1] - 12)
            right, bottom = min(small[0], box[2] + 12), min(small[1], box[3] + 12)
            out.append(new.crop((left * 4, top * 4, right * 4, bottom * 4)))
    return out


FREEZE = """
local animator = Players.LocalPlayer.Character:FindFirstChildOfClass("Humanoid").Animator
if not _G.__slTrack or _G.__slTrackId ~= {id} then
	if _G.__slTrack then _G.__slTrack:Stop(0) end
	local animation = Instance.new("Animation")
	animation.AnimationId = {id}
	local track = animator:LoadAnimation(animation)
	track.Priority = Enum.AnimationPriority.Action4
	track:Play(0)
	local began = os.clock()
	while track.Length == 0 and os.clock() - began < 6 do task.wait() end
	assert(track.Length > 0, "animation did not load")
	track:AdjustSpeed(0)
	_G.__slTrack, _G.__slTrackId = track, {id}
end
_G.__slTrack.TimePosition = math.min({time}, _G.__slTrack.Length - 0.01)
task.wait(0.08)
return _G.__slTrack.Length
"""


def film(arguments, studio_id):
    """One picture per moment of an animation on the player's own character (Play only)."""
    asset = str(arguments["anim"])
    asset = asset if ":" in asset else "rbxassetid://" + asset
    views, _ = views_of({"views": arguments.get("views") or [[4, 1.6, -7, 0, 0.4, -0.8]], "me": True}, studio_id, "Client")
    images, length = [], "?"
    try:
        for camera, target in views[:2]:
            for moment in (arguments.get("times") or [0, 0.2, 0.4, 0.6, 0.8, 1])[:12]:
                ok, length, _ = run_luau(FREEZE.format(id=long_string(asset), time=float(moment)), "Client", studio_id)
                if not ok:
                    return text_result(length, True)
                images.append(picture(studio_id, "Client", camera, target))
    finally:
        run_luau("if _G.__slTrack then _G.__slTrack:Stop(0) _G.__slTrack = nil end", "Client", studio_id, helpers=False)
    return {"content": [{"type": "text", "text": f"length {length}"}, encode(sheet(images, int(arguments.get("width", 260)), True))], "isError": False}


FIND_BUTTON = """
local wanted, nth = {wanted}, {nth}
local gui = game:GetService("Players").LocalPlayer:WaitForChild("PlayerGui")
local function visible(o)
	while o and o ~= gui do
		if o:IsA("GuiObject") and not o.Visible then return false end
		if o:IsA("LayerCollector") and not o.Enabled then return false end
		o = o.Parent
	end
	return true
end
local function labels(b)
	local out = {{ b.Name }}
	for _, d in {{ b, unpack(b:GetDescendants()) }} do
		if (d:IsA("TextLabel") or d:IsA("TextButton")) and d.Text ~= "" then out[#out + 1] = d.Text end
	end
	return out
end
local began = os.clock()
repeat
	local hits, seen = {{}}, {{}}
	for _, b in gui:GetDescendants() do
		if b:IsA("GuiButton") and b.AbsoluteSize.X > 1 and visible(b) then
			local names = labels(b)
			seen[#seen + 1] = names[2] or names[1]
			if table.find(names, wanted) then hits[#hits + 1] = b end
		end
	end
	if hits[nth] then
		local at = hits[nth].AbsolutePosition + hits[nth].AbsoluteSize / 2
		return math.floor(at.X) .. " " .. math.floor(at.Y)
	end
	if os.clock() - began > 5 then return "none " .. table.concat(seen, ", "):sub(1, 600) end
	task.wait(0.2)
until false
"""


def spot_of(name, studio_id):
    """Screen position of a visible button, by its text or Name; "Info #2" means the second one. Waits up to 5 s for it."""
    match = re.fullmatch(r"(.+?)\s+#(\d+)", name)
    wanted, nth = (match.group(1), int(match.group(2))) if match else (name, 1)
    ok, text, _ = run_luau(FIND_BUTTON.format(wanted=long_string(wanted), nth=nth), "Client", studio_id, exact=True)
    if not ok or text.startswith("none"):
        raise RuntimeError(f"no visible button {name}; there are: {text[5:]}" if ok else text[:300])
    return [float(number) for number in text.split()]


def tool_press(arguments):
    """Mouse and keyboard in short words: click 900 450 | click Buy | down | up | right 10 20 | key E | hold W 1.5 | type hello | wait 0.5"""
    studio_id = studio.pick(arguments.get("studio_id"))
    spot = [600, 400]
    for step in arguments.get("do") or []:
        verb, *rest = step.split() or [""]
        if verb in ("wait", "key", "hold", "type") and not rest:
            return text_result(f"{verb} needs something after it, like: wait 0.5, key E, hold W 1.5, type hello", True)
        if verb == "wait":
            time.sleep(min(float(rest[0]), 20))
            continue
        if verb in ("click", "down", "up", "right", "move"):
            if len(rest) == 2 and all(re.fullmatch(r"-?\d+(\.\d+)?", word) for word in rest):
                spot = [float(rest[0]), float(rest[1])]
            elif rest:
                spot = spot_of(" ".join(rest), studio_id)
            actions = [{"action": "moveTo", "x": spot[0], "y": spot[1]}]
            if verb != "move":
                actions.append({"action": {"down": "mouseButtonDown", "up": "mouseButtonUp"}.get(verb, "mouseButtonClick"), "mouse_button": "right" if verb == "right" else "left"})
            result = studio.call("user_mouse_input", {"actions": actions, "datamodel_type": "Client"}, studio_id)
        elif verb == "hold":
            held = min(float(rest[1]) if len(rest) > 1 else 1, 20)  # read before the key goes down, or a typo leaves it down
            studio.call("user_keyboard_input", {"actions": [{"action": "keyDown", "key_code": rest[0]}], "datamodel_type": "Client"}, studio_id)
            time.sleep(held)
            result = studio.call("user_keyboard_input", {"actions": [{"action": "keyUp", "key_code": rest[0]}], "datamodel_type": "Client"}, studio_id)
        elif verb in ("key", "type"):
            action = {"action": "keyPress", "key_code": rest[0]} if verb == "key" else {"action": "textInput", "text_inputs": step[5:]}
            result = studio.call("user_keyboard_input", {"actions": [action], "datamodel_type": "Client"}, studio_id)
        else:
            return text_result(f"unknown: {step}", True)
        if result.get("isError"):
            return text_result(f"{step}: {text_of(result)[:300]}", True)
    return text_result("ok")


def tool_shot(arguments):
    studio_id = studio.pick(arguments.get("studio_id"))
    model = model_of(studio_id)
    if arguments.get("anim"):
        return film(arguments, studio_id)
    views, square = views_of(arguments, studio_id, model)
    if views:
        whole = [picture(studio_id, model, camera, target) for camera, target in views[:6]]
        images = changes_only(whole, arguments, model)
        if not images:
            return text_result("nothing visible changed in this view")
        width = int(arguments.get("width", 400))
        if arguments.get("changed") and images != whole:
            square, width = False, max(100, round(max(image.width for image in images) * width / whole[0].width))
        return {"content": [encode(sheet(images, width, square))], "isError": False}
    images = changes_only([picture(studio_id, model, arguments.get("camera"), arguments.get("target"))], arguments, model)
    if not images:
        return text_result("nothing visible changed in this view")
    image = images[0]
    crop = arguments.get("crop")
    if crop and len(crop) == 4:
        x0, y0, x1, y1 = (min(max(float(v), 0.0), 1.0) for v in crop)
        if x1 > x0 and y1 > y0:
            image = image.crop((round(x0 * image.width), round(y0 * image.height), round(x1 * image.width), round(y1 * image.height)))
    width = int(arguments.get("width", 800))
    if 0 < width < image.width:
        image = image.resize((width, max(1, round(image.height * width / image.width))))
    return {"content": [encode(image)], "isError": False}


# Mesh export ---------------------------------------------------------------------------------

EXPORT = """
local root = path({target}) assert(root, "not found")
local assets = game:GetService("AssetService")
local origin = root:IsA("BasePart") and root.CFrame or root:GetPivot()
local out, skipped = {{}}, {{}}
for _, p in {{ root, unpack(root:GetDescendants()) }} do
	if p:IsA("MeshPart") then
		local ok, mesh = pcall(assets.CreateEditableMeshAsync, assets, Content.fromUri(p.MeshId))
		if ok then
			local at, ids, low, high = {{}}, {{}}, Vector3.one * math.huge, -Vector3.one * math.huge
			for _, v in mesh:GetVertices() do local q = mesh:GetPosition(v) at[v] = q low = low:Min(q) high = high:Max(q) end
			local centre, size = (low + high) / 2, (high - low):Max(Vector3.one * 1e-6)
			local scale, frame = p.Size / size, origin:ToObjectSpace(p.CFrame)
			local v, f, bad, n = {{}}, {{}}, 0, 0
			for id, q in at do n += 1 ids[id] = n local w = frame * ((q - centre) * scale) v[#v + 1] = string.format("%.4f %.4f %.4f", w.X, w.Y, w.Z) end
			for _, face in mesh:GetFaces() do
				local c = mesh:GetFaceVertices(face)
				local g = ((at[c[2]] - centre) * scale - (at[c[1]] - centre) * scale):Cross((at[c[3]] - centre) * scale - (at[c[1]] - centre) * scale)
				local normal = mesh:GetNormal(mesh:GetFaceNormals(face)[1])
				if normal and g:Dot(normal / scale) < 0 then bad += 1 end
				f[#f + 1] = ids[c[1]] .. " " .. ids[c[2]] .. " " .. ids[c[3]]
			end
			mesh:Destroy()
			out[#out + 1] = {{ n = p.Name, c = p.Color:ToHex(), t = p.Transparency, v = v, f = f, bad = bad }}
		else
			skipped[#skipped + 1] = p.Name
		end
	end
end
_G.__slExport = j({{ parts = out, skipped = skipped }})
return #out
"""


def tool_export(arguments):
    studio_id = studio.pick(arguments.get("studio_id"))
    target, path = arguments["target"], os.path.abspath(arguments["file"])
    ok, text, _ = run_luau(EXPORT.format(target=long_string(target)), studio_id=studio_id)
    if not ok:
        return text_result(text, True)
    data = json.loads(fetch_string("_G.__slExport", studio_id))
    run_luau("_G.__slExport = nil", studio_id=studio_id, helpers=False)
    if not data["parts"]:
        return text_result("no readable meshes; locked: " + ", ".join(data["skipped"][:20]), True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    base = os.path.splitext(path)[0]
    rows, offset, used, report, total = [f"mtllib {os.path.basename(base)}.mtl"], 1, {}, [], 0
    colours = {}
    for part in data["parts"]:
        used[part["n"]] = used.get(part["n"], 0) + 1
        name = re.sub(r"\s", "_", part["n"]) + ("" if used[part["n"]] == 1 else f"_{used[part['n']]}")
        flip = part["bad"] == len(part["f"]) and part["bad"] > 0 and arguments.get("fix", True)
        colours[part["c"]] = part["t"]
        rows += [f"o {name}", f"usemtl {part['c']}"] + ["v " + v for v in part["v"]]
        for face in part["f"]:
            corners = [int(i) + offset - 1 for i in face.split()]
            rows.append("f " + " ".join(map(str, corners[::-1] if flip else corners)))
        offset += len(part["v"])
        total += len(part["f"])
        note = "" if not part["bad"] else (" INSIDE OUT" + (", flipped" if flip else "")) if part["bad"] == len(part["f"]) else f" {part['bad']} faces disagree with normals"
        report.append(f"{name} {part['c']} t{len(part['f'])}{note}")
    with open(base + ".obj", "w", encoding="utf-8") as handle:
        handle.write("\n".join(rows) + "\n")
    with open(base + ".mtl", "w", encoding="utf-8") as handle:
        for colour, transparency in colours.items():
            red, green, blue = (int(colour[i:i + 2], 16) / 255 for i in (0, 2, 4))
            handle.write(f"newmtl {colour}\nKd {red:.4f} {green:.4f} {blue:.4f}\nd {1 - transparency:.2f}\n")
    locked = f"\nlocked, skipped: {', '.join(data['skipped'][:20])}" if data["skipped"] else ""
    return text_result(f"{base}.obj: {len(data['parts'])} pieces, {total} triangles\n" + "\n".join(report) + locked, False, 3000)


# Upload --------------------------------------------------------------------------------------


def tool_upload(arguments):
    from features import upload_model

    studio_id = studio.pick(arguments.get("studio_id"))
    path = os.path.abspath(arguments["file"])
    if not os.path.isfile(path):
        return text_result("no such file: " + path, True)
    asset = upload_model(path, arguments.get("name") or os.path.splitext(os.path.basename(path))[0], studio_id)
    code = (
        f"local out = {{}} for _, r in game:GetObjects('rbxassetid://{asset}') do for _, p in {{ r, unpack(r:GetDescendants()) }} do if p:IsA('MeshPart') then "
        "out[#out + 1] = p.Name .. ' mesh ' .. (p.MeshId:match('%d+') or '-') .. ' tex ' .. (p.TextureID:match('%d+') or '-') .. ' size ' .. tostring(p.Size) .. ' at ' .. tostring(p.Position) end end r:Destroy() end return table.concat(out, '\\n')"
    )
    ok, text, _ = run_luau(code, studio_id=studio_id)
    return text_result(f"asset {asset}\n" + (text if ok else "uploaded, but could not be read back: " + text[:200]))


# Push edited scripts -------------------------------------------------------------------------


def tool_push(arguments):
    import features

    studio_id = studio.pick(arguments.get("studio_id"))
    folder = os.path.abspath(arguments["folder"])
    root = os.path.join(DATA, "sync", place_key(studio_id))
    index = features.load_index(root)
    if os.path.normcase(folder) == os.path.normcase(root):
        return text_result("folder must be a copy, not the mirror itself", True)
    done, same, problems, before = [], 0, [], {}
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".luau"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8-sig", newline="") as handle:
            text = handle.read().replace("\r\n", "\n")  # Luau turns them into \n on the way in
        entry = index.get(name)
        if entry:
            with open(os.path.join(root, name), encoding="utf-8", newline="") as handle:
                if handle.read().replace("\r\n", "\n") == text:
                    same += 1
                    continue
        if not entry and not arguments.get("create"):
            problems.append(f"{name}: not in the game (create=true makes a ModuleScript)")
            continue
        source = send_string("push", text, studio_id)
        if entry:
            code = (
                f"local s = path({json.dumps(entry['path'])}) assert(s, 'script is gone') if hash(s.Source) ~= {json.dumps(entry['hash'])} then error('changed in Studio since the last sync', 0) end "
                f"edit(s, {{ {{ s.Source, {source} }} }}) return hash(s.Source)"
            )
        else:
            parent, _, child = name[:-5].rpartition(".")
            code = (
                f"local p = path({json.dumps(parent)}) assert(p, 'no parent') assert(not p:FindFirstChild({json.dumps(child)}), 'already there') local text = {source} "
                "local fine, why = loadstring(text) assert(fine, why) "
                f"local m = Instance.new('ModuleScript') m.Name = {json.dumps(child)} game:GetService('ScriptEditorService'):UpdateSourceAsync(m, function() return text end) m.Parent = p return hash(m.Source)"
            )
        ok, result, edits = run_luau(code, studio_id=studio_id, exact=True)
        if edits:
            for path, old in history.record(edits, studio_id).items():
                before.setdefault(path, old)
        if not ok:
            problems.append(f"{name}: {result[:160]}")
            continue
        with open(os.path.join(root, name), "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        index[name] = {"path": entry["path"] if entry else name[:-5], "class": entry["class"] if entry else "ModuleScript", "hash": result.strip()}
        done.append(name[:-5].rsplit(".", 1)[-1])
    write_json(os.path.join(root, "_index.json"), index)
    lines = [f"{len(done)} pushed, {same} unchanged, {len(problems)} not pushed"]
    if done:
        lines.append(", ".join(done))
    return text_result("\n".join(lines + problems) + quality.report(before, studio_id), bool(problems))


# Live code and profiler ----------------------------------------------------------------------

LIVE = open(os.path.join(HERE, "live.luau"), encoding="utf-8").read().replace("\r\n", "\n")
LIVE_END = """
end, function(problem) return tostring(problem) .. "\\n" .. debug.traceback("", 2) end))
local parts = {}
for i = 2, got.n do parts[#parts + 1] = show(got[i]) end
SLOut.Value = string.sub(table.concat(parts, "\\n"), 1, 190000)
script:SetAttribute("Done", if got[1] then "ok" else "error")
"""
LIVE_RUN = """
local source = {source}
local onClient = {client}
local s = Instance.new(if onClient then "LocalScript" else "Script")
s.Name = "SLLive"
local out = Instance.new("StringValue")
out.Name = "Out"
out.Parent = s
s.Source = source
s.Parent = if onClient then Players.LocalPlayer.PlayerScripts else SSS
local began = os.clock()
while not s:GetAttribute("Done") and os.clock() - began < {limit} do task.wait() end
local state, text = s:GetAttribute("Done") or "timeout", out.Value
if state == "timeout" then s:Destroy() else s.Name = "SLLiveDone" end
return state, text
"""


def run_live(code, datamodel, studio_id, timeout=30):
    """Runs Luau in the game's own VM during Play, so require() gives the very modules the game uses.
    The script stays until Play ends: destroying it would cut every connection the code led to."""
    if datamodel not in ("Server", "Client"):
        return False, "live needs Play and datamodel Server or Client"
    source = LIVE + code + LIVE_END
    lead = LIVE.count("\n")
    ok, why, _ = run_luau(f"local fine, why = loadstring({long_string(source)}) return why or 'ok'", studio_id=studio_id, exact=True)
    if ok and why.strip() != "ok":
        return False, re.sub(r"^.*?\]?:(\d+):", lambda m: f"line {int(m.group(1)) - lead}:", why)
    call = LIVE_RUN.format(source=long_string(source), client=str(datamodel == "Client").lower(), limit=float(timeout))
    ok, text, _ = run_luau(call, datamodel, studio_id, exact=True)
    if not ok:
        return False, text
    state, _, body = text.partition("\n")
    body = re.sub(r"(?:[\w.]*SLLive\"?\]?|\[string [^\]]*\]):(\d+)", lambda m: f"line {int(m.group(1)) - lead}", body)
    if state == "timeout":
        return False, f"still running after {timeout} s (timeout= for longer); it was stopped. {body}"
    if state != "ok":
        body = "\n".join(line for line in body.split("\n") if line.strip() and not re.match(r"line -?\d+ function xpcall|line [0-9]+$", line))
    return state == "ok", body


PROFILE = """
local service = game:GetService("ScriptProfilerService")
local player = {player}
local got
local link = service.OnNewData:Connect(function(from, json) if (from ~= nil) == (player ~= nil) then got = json end end)
if player then service:ClientStart(player, 1000) else service:ServerStart(1000) end
task.wait({seconds})
if player then service:ClientRequestData(player) else service:ServerRequestData() end
local began = os.clock()
while not got and os.clock() - began < 6 do task.wait(0.05) end
if player then service:ClientStop(player) else service:ServerStop() end
link:Disconnect()
assert(got, "the profiler sent no data")
_G.__slProfile = got
return #got
"""


def tool_profile(arguments):
    """Slowest functions of the running game, in ms of work per second."""
    studio_id = studio.pick(arguments.get("studio_id"))
    seconds = min(float(arguments.get("seconds", 5)), 30)
    lines = []
    for side in [arguments["side"]] if arguments.get("side") else ["Server", "Client"]:
        ok, text, _ = run_luau(PROFILE.format(player="Players:GetPlayers()[1]" if side == "Client" else "nil", seconds=seconds), "Server", studio_id)
        if not ok:
            return text_result(text, True)
        data = json.loads(fetch_string("_G.__slProfile", studio_id, datamodel="Server"))
        rows = {}
        for item in data.get("Functions", []):
            source = str(item.get("Source") or "")
            if not source or source.startswith(("[C]", "GC")) or "builtin" in source:
                continue
            name = source.rsplit(".", 1)[-1]
            key = f"{name}:{item.get('Line', '?')} {item.get('Name') or 'body'}"
            rows[key] = max(rows.get(key, 0), float(item.get("TotalDuration", 0)))
        wanted = str(arguments.get("filter", "")).lower()
        top = sorted(((v, k) for k, v in rows.items() if wanted in k.lower()), reverse=True)[: int(arguments.get("top", 12))]
        lines.append(f"{side}, ms of work per second (1000 = one full core), callees included:")
        lines += [f"  {v / seconds / UNIT:8.2f}  {k}" for v, k in top] or ["  nothing"]
    return text_result("\n".join(lines))


UNIT = 1000


# Usage meter ---------------------------------------------------------------------------------

USAGE = os.path.join(DATA, "usage.json")
usage_lock = threading.Lock()


def read_usage():
    try:
        with open(USAGE, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def note_usage(name, arguments, result):
    """Counts roughly what a call cost: 4 characters or 750 pixels are about one token."""
    try:
        from PIL import Image

        spent = 0
        for part in result.get("content", []):
            if part.get("type") == "image":
                width, height = Image.open(io.BytesIO(base64.b64decode(part["data"]))).size
                spent += width * height // 750
            else:
                spent += len(part.get("text", "")) // 4
        with usage_lock:
            data = read_usage()
            row = data.setdefault(time.strftime("%Y-%m-%d"), {}).setdefault(name, [0, 0, 0])
            row[0] += 1
            row[1] += len(json.dumps(arguments)) // 4
            row[2] += spent
            for day in sorted(data)[:-60]:
                del data[day]
            write_json(USAGE, data)
    except Exception:
        pass


def tool_stats(arguments):
    data, total = read_usage(), {}
    days = sorted(data)[-max(1, int(arguments.get("days", 1))):]
    for day in days:
        for name, row in data[day].items():
            total[name] = [a + b for a, b in zip(total.get(name, [0, 0, 0]), row)]
    rows = sorted(total.items(), key=lambda item: -(item[1][1] + item[1][2]))
    lines = [f"{name}: {calls} calls, {sent} sent, {got} back" for name, (calls, sent, got) in rows]
    return text_result((f"{days[0]} to {days[-1]}, tokens (estimate)\n" if days else "nothing counted yet") + "\n".join(lines))
