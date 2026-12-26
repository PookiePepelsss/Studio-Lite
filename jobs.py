"""Whole jobs in one call: compare things side by side, find an asset everywhere, replace it everywhere, upload any file."""

import json
import math
import os
import re
import time

import extras
import history
from core import config, long_string, run_luau, studio, text_of, text_result

DIRECTIONS = {
    "corner": (0.75, 0.5, 1.0), "front": (0, 0.12, 1), "back": (0, 0.12, -1), "right": (1, 0.12, 0), "left": (-1, 0.12, 0),
    "top": (0.01, 1, 0.01), "below": (0.7, -0.6, 0.9), "behind": (-0.75, 0.5, -1.0),
}
STAGE = """
local list, same = %s, %s
local folder = Instance.new("Folder") folder.Name = "StudioLiteStage" folder.Archivable = false
local out = {}
for index, name in list do
	local plain, yaw = name:match("^(.-)@(%%-?%%d+)$")
	name = plain or name
	local source = path(name)
	assert(source, "not found: " .. name)
	local model = Instance.new("Model")
	for _, part in { source, unpack(source:GetDescendants()) } do
		if part:IsA("BasePart") and part.Transparency < 1 and not part:IsA("Terrain") then
			local copy = part:Clone()
			for _, child in copy:GetChildren() do
				if not (child:IsA("DataModelMesh") or child:IsA("SurfaceAppearance") or child:IsA("Decal") or child:IsA("Light") or child:IsA("SurfaceGui")) then child:Destroy() end
			end
			copy.Anchored = true
			copy.Parent = model
		end
	end
	assert(model:FindFirstChildWhichIsA("BasePart"), "nothing visible in " .. name)
	model.Parent = folder
	local _, size = model:GetBoundingBox()
	if same then model:ScaleTo(6 / size.Magnitude) end
	if yaw then model:PivotTo(CFrame.Angles(0, math.rad(tonumber(yaw) :: number), 0) * model:GetPivot()) end
	local at = V3(index * 400, 5000, 0)
	model:TranslateBy(at - model:GetBoundingBox().Position)
	local _, now = model:GetBoundingBox()
	out[index] = { at.X, at.Y, at.Z, now.Magnitude / 2, size.X, size.Y, size.Z }
end
folder.Parent = workspace
return j(out)"""
CLEAR = 'local s = workspace:FindFirstChild("StudioLiteStage") if s then s:Destroy() end return 1'


PRELOAD = """
local stage, done, count = workspace:FindFirstChild("StudioLiteStage"), false, 0
if not stage then return 0 end
for _, d in stage:GetDescendants() do if d:IsA("MeshPart") or d:IsA("DataModelMesh") or d:IsA("Decal") or d:IsA("SurfaceAppearance") or d:IsA("SurfaceGui") then count += 1 end end
if count > 0 then
	task.spawn(function() pcall(function() game:GetService("ContentProvider"):PreloadAsync({ stage }) end) done = true end)
	local start = os.clock()
	while not done and os.clock() - start < 8 do task.wait(0.05) end
end
return count"""


def settle(arguments, studio_id, camera, target):
    """Waits until the staged things are really drawn: plain parts at once, meshes and textures when the picture stops changing."""
    from PIL import ImageChops, ImageStat

    if "settle" in arguments:
        return time.sleep(float(arguments["settle"]))
    ok, text, _ = run_luau(PRELOAD, studio_id=studio_id, exact=True)
    if ok and text.strip() == "0":
        return time.sleep(0.3)
    last = None
    for _ in range(8):
        time.sleep(0.4)
        now = square_shot(studio_id, camera, target, 64)
        if last and ImageStat.Stat(ImageChops.difference(now, last).convert("L")).mean[0] < 0.6:
            return None
        last = now
    return None


def stage(items, same, studio_id):
    names = "{" + ",".join(long_string(i) for i in items) + "}"
    ok, text, _ = run_luau(STAGE % (names, "true" if same else "false"), studio_id=studio_id, exact=True)
    if not ok:
        run_luau(CLEAR, studio_id=studio_id)
        raise RuntimeError(text)
    return json.loads(text.strip().splitlines()[0])


def aim(box, angle, radius, near=1.0, shift=(0.0, 0.0)):
    """Camera and target for one side of a staged object; near < 1 goes closer, shift moves in half picture widths."""
    length = math.sqrt(sum(v * v for v in DIRECTIONS[angle]))
    toward = [v / length for v in DIRECTIONS[angle]]
    flat = math.hypot(toward[0], toward[2]) or 1
    right = (toward[2] / flat, 0.0, -toward[0] / flat)
    up = (toward[1] * right[2] - toward[2] * right[1], toward[2] * right[0] - toward[0] * right[2], toward[0] * right[1] - toward[1] * right[0])
    distance = max(radius, 0.2) / math.sin(extras.HALF_FOV) * 0.95
    half = distance * math.tan(extras.HALF_FOV)
    target = [box[k] + (right[k] * shift[0] + up[k] * shift[1]) * half for k in range(3)]
    return [target[k] + toward[k] * distance * near for k in range(3)], target


def square_shot(studio_id, camera, target, width):
    from PIL import Image

    shot = extras.picture(studio_id, "Edit", camera, target)
    side = min(shot.size)
    left, top = (shot.width - side) // 2, (shot.height - side) // 2
    return shot.crop((left, top, left + side, top + side)).resize((width, width), Image.LANCZOS)


def most_different(first, second, cells=12):
    """Where two pictures differ most, as (right, up) in half picture widths, and how much on average (0-255)."""
    from PIL import Image, ImageChops, ImageStat

    apart = ImageChops.difference(first.convert("RGB"), second.convert("RGB")).convert("L")
    small = apart.resize((cells, cells), Image.BOX)
    grid = [[small.getpixel((x, y)) for x in range(cells)] for y in range(cells)]
    best = max(((sum(grid[y + b][x + a] for a in range(4) for b in range(4)), x, y) for x in range(cells - 3) for y in range(cells - 3)))
    return ((best[1] + 2) / cells * 2 - 1, 1 - (best[2] + 2) / cells * 2), ImageStat.Stat(apart).mean[0]


def page_of(cells, columns, width):
    """One labelled sheet of square pictures: cells are (image, label)."""
    from PIL import Image, ImageDraw, ImageFont

    page = Image.new("RGB", (columns * width, -(-len(cells) // columns) * (width + 20)), (24, 26, 30))
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(14)
    for n, (image, label) in enumerate(cells):
        left, top = n % columns * width, n // columns * (width + 20)
        page.paste(image, (left, top))
        draw.text((left + 4, top + width + 2), label[-width // 8:], fill=(235, 235, 235), font=font)
    return page


def sheets(named, arguments, studio_id):
    """Pictures of (path, label) rows as image parts, 16 per sheet."""
    angles = [a for a in (arguments.get("angles") or ["corner"]) if a in DIRECTIONS][:4] or ["corner"]
    same, width, out = arguments.get("same_size", True), int(arguments.get("width", 300)), []
    for start in range(0, len(named), 16):
        part = named[start : start + 16]
        boxes = stage([path for path, _ in part], same, studio_id)
        try:
            reach = max(b[3] for b in boxes)
            settle(arguments, studio_id, *aim(boxes[-1], angles[0], boxes[-1][3] if same else reach))
            cells = [(square_shot(studio_id, *aim(box, angle, box[3] if same else reach), width), label + (" " + angle if len(angles) > 1 else ""))
                     for box, (_, label) in zip(boxes, part) for angle in angles]
        finally:
            run_luau(CLEAR, studio_id=studio_id)
        page = page_of(cells, len(angles) if len(angles) > 1 else min(4, len(cells)), width)
        if arguments.get("file"):
            stem, end = os.path.splitext(os.path.abspath(arguments["file"]))
            page.save(stem + (str(start // 16 + 1) if start else "") + end)
        out.append(extras.encode(page))
        arguments["boxes"] = arguments.get("boxes", []) + boxes
    return out


def compare_pairs(arguments, studio_id):
    """Old next to new from the same side, then both again up close where they differ most."""
    pairs = [list(pair)[:2] for pair in arguments["pairs"]]
    pairs, late = pairs[:6], pairs[6:]
    angles = [a for a in (arguments.get("angles") or ["corner"]) if a in DIRECTIONS][:3] or ["corner"]
    width, zoom = int(arguments.get("width", 300)), arguments.get("zoom", True)
    boxes = stage([path for pair in pairs for path in pair], arguments.get("same_size", True), studio_id)
    cells, notes = [], []
    try:
        settle(arguments, studio_id, *aim(boxes[-1], angles[0], boxes[-1][3]))
        for n, (old, new) in enumerate(pairs):
            sides = boxes[n * 2], boxes[n * 2 + 1]
            radius, name = max(side[3] for side in sides), new.split(".")[-1]
            for angle in angles:
                views = [square_shot(studio_id, *aim(side, angle, radius), width) for side in sides]
                spot, apart = most_different(*views)
                cells += [(views[0], f"{name} OLD {angle}"), (views[1], f"{name} NEW {angle}")]
                if zoom:
                    cells += [(square_shot(studio_id, *aim(side, angle, radius, 0.4, spot), width), f"{word} close") for side, word in zip(sides, ("OLD", "NEW"))]
                notes.append(f"{name} {angle}: old {sides[0][4]:.2f} x {sides[0][5]:.2f} x {sides[0][6]:.2f}, new {sides[1][4]:.2f} x {sides[1][5]:.2f} x {sides[1][6]:.2f}, differs {apart:.1f}/255")
    finally:
        run_luau(CLEAR, studio_id=studio_id)
    if late:
        notes.append("NOT SHOWN, 6 pairs at a time: " + ", ".join(new for _, new in late))
    page = page_of(cells, 4 if zoom else 2 * min(2, len(cells) // 2), width)
    if arguments.get("file"):
        page.save(os.path.abspath(arguments["file"]))
    return {"content": [{"type": "text", "text": "\n".join(notes)}, extras.encode(page)], "isError": False}


def tool_compare(arguments):
    studio_id = studio.pick(arguments.get("studio_id"))
    arguments = dict(arguments)
    if arguments.get("pairs"):
        return compare_pairs(arguments, studio_id)
    items = list(arguments.get("items") or [])
    items, late = items[:16], items[16:]
    if not items:
        return text_result("compare needs items or pairs", True)
    images = sheets([(item, item.split(".")[-1]) for item in items], arguments, studio_id)
    sizes = "\n".join(f"{n.split('.')[-1]} {b[4]:.2f} x {b[5]:.2f} x {b[6]:.2f}" for n, b in zip(items, arguments["boxes"]))
    if late:
        sizes += "\nNOT SHOWN, 16 at a time: " + ", ".join(late)
    return {"content": [{"type": "text", "text": sizes}] + images, "isError": False}


FIND = """
local id = %s
local whole = "%%f[%%d]" .. id .. "%%f[%%D]" -- never a piece of a longer number
local found, scripts, has = {}, {}, {}
local NAMES = { "MeshId", "TextureID", "TextureId", "Texture", "SoundId", "AnimationId", "Image", "HoverImage", "PressedImage", "ColorMap", "NormalMap", "MetalnessMap", "RoughnessMap",
	"Graphic", "ShirtTemplate", "PantsTemplate", "OverlayTextureId", "BaseTextureId", "Video", "SkyboxBk", "SkyboxDn", "SkyboxFt", "SkyboxLf", "SkyboxRt", "SkyboxUp" }
for _, root in { workspace, RS, SSS, SS, SP, Lighting, game:GetService("StarterGui"), game:GetService("StarterPack"), game:GetService("SoundService"), game:GetService("ReplicatedFirst") } do
	for _, d in root:GetDescendants() do
		if d:IsA("LuaSourceContainer") then
			if d.Source:find(whole) then scripts[#scripts + 1] = d end
		else
			if not has[d.ClassName] then
				local own = {}
				for _, name in NAMES do
					if name == "ColorMap" and d:IsA("Decal") then continue end -- the same picture as Texture
					local ok, value = pcall(function() return (d :: any)[name] end)
					if ok and type(value) == "string" then own[#own + 1] = name end
				end
				has[d.ClassName] = own
			end
			for _, name in has[d.ClassName] do
				local ok, value = pcall(function() return (d :: any)[name] end)
				if ok and type(value) == "string" and value:match("%%d+") == id then found[#found + 1] = { d, name } end
			end
		end
	end
end
"""


def digits(value):
    match = re.search(r"\d{5,}", str(value))
    if not match:
        raise ValueError(f"no asset id in {value}")
    return match.group(0)


listed = {}  # id -> how many places the last `uses` showed


def grouped(lines):
    """"Workspace.Map.Sign1.Decal Texture" lines as one line per area and property, with an ending they all share said once."""
    areas = {}
    for line in lines:
        name, _, rest = line.partition("\t")
        steps = name.split(".")
        areas.setdefault((".".join(steps[:2]), rest), []).append(steps[2:])
    out = []
    for (area, rest), names in areas.items():
        last = names[0][-1:]
        shared = len(names) > 1 and last and all(len(steps) > 1 and steps[-1:] == last for steps in names)
        counts = {}
        for steps in names:
            short = ".".join(steps[:-1] if shared else steps)
            counts[short] = counts.get(short, 0) + 1
        inside = ", ".join(short + (f" x{n}" if n > 1 else "") for short, n in counts.items())
        out.append(area + (f".*.{last[0]}" if shared else "") + " " + rest + (": " + inside if inside else ""))
    return out


def tool_uses(arguments):
    code = FIND % long_string(digits(arguments["id"])) + """
local out = {}
local ok, info = pcall(game:GetService("MarketplaceService").GetProductInfoAsync, game:GetService("MarketplaceService"), tonumber(id))
out[1] = if ok then f("%s by %s (%s), %d objects, %d scripts", info.Name, info.Creator.Name, tostring(info.Creator.CreatorTargetId), #found, #scripts) else f("%d objects, %d scripts", #found, #scripts)
for _, item in found do
	local d = item[1]
	out[#out + 1] = d:GetFullName() .. "\\t" .. item[2] .. (if d:IsA("MeshPart") then f(" %.2f,%.2f,%.2f", d.Size.X, d.Size.Y, d.Size.Z) else "")
end
for _, s in scripts do
	for n, line in s.Source:split("\\n") do if line:find(whole) then out[#out + 1] = f("%s:%d %s", s:GetFullName(), n, (line:gsub("%s+", " ")):sub(1, 140)) end end
end
return table.concat(out, "\\n")"""
    ok, text, _ = run_luau(code, studio_id=studio.pick(arguments.get("studio_id")), exact=True)
    if ok:
        lines = text.strip("\n").split("\n")
        objects = [line for line in lines[1:] if "\t" in line]
        listed[digits(arguments["id"])] = len(objects)
        text = "\n".join(lines[:1] + grouped(objects) + [line for line in lines[1:] if "\t" not in line])
    return text_result(text, not ok, int(arguments.get("max_chars", 6000)))


SWAP = """
local new, keep, dry = %s, %s, %s
local out, cache = {}, {}
local function mesh(fidelity)
	if not cache[fidelity] then
		for _ = 1, 12 do
			local ok, part = pcall(game:GetService("AssetService").CreateMeshPartAsync, game:GetService("AssetService"), Content.fromAssetId(tonumber(new)), { CollisionFidelity = fidelity })
			if ok then cache[fidelity] = part break end
			task.wait(1.5)
		end
		assert(cache[fidelity], "new mesh does not load: " .. new)
	end
	return cache[fidelity]
end
for _, item in found do if item[2] == "MeshId" and item[1]:IsA("MeshPart") then mesh(item[1].CollisionFidelity) end end
if dry then return f("would change %%d objects, %%d scripts", #found, #scripts) end
rec("swap " .. id, function()
	for _, item in found do
		local d, name = item[1], item[2]
		if name == "MeshId" and d:IsA("MeshPart") then
			local source, size, frame = mesh(d.CollisionFidelity), d.Size, d.CFrame
			local material, shadow, color = d.Material, d.CastShadow, d.Color
			d:ApplyMesh(source)
			d.Material, d.CastShadow, d.Color = material, shadow, color
			d.Size = if keep == "size" then size elseif keep == "height" then source.Size * (size.Y / source.Size.Y) else source.Size
			d.CFrame = frame * CFrame.new(0, (d.Size.Y - size.Y) / 2, 0)
		else
			(d :: any)[name] = "rbxassetid://" .. new
		end
		out[#out + 1] = d:GetFullName() .. "\t" .. name
	end
end)
for _, s in scripts do
	local text, n = s.Source:gsub(whole, new)
	edit(s, { { s.Source, text } })
	out[#out + 1] = f("%%s x%%d", s:GetFullName(), n)
end
return f("%%d objects, %%d scripts changed", #found, #scripts) .. "\\n" .. table.concat(out, "\\n")"""


def tool_swap(arguments):
    keep = arguments.get("keep", "size")
    if keep not in ("size", "height", "new"):
        return text_result("keep is size, height or new", True)
    code = FIND % long_string(digits(arguments["old"])) + SWAP % (long_string(digits(arguments["new"])), long_string(keep), "true" if arguments.get("dry_run") else "false")
    studio_id = studio.pick(arguments.get("studio_id"))
    ok, text, edits = run_luau(code, studio_id=studio_id, exact=True)
    if edits:
        history.record(edits, studio_id)
    if ok and not arguments.get("dry_run"):
        lines = text.strip("\n").split("\n")
        objects = [line for line in lines[1:] if "\t" in line]
        if objects and listed.pop(digits(arguments["old"]), None) == len(objects):
            text = lines[0] + ", the same places `uses` listed"
        else:
            text = "\n".join(lines[:1] + grouped(objects) + [line for line in lines[1:] if "\t" not in line])
    return text_result(text, not ok, int(arguments.get("max_chars", 5000)))


KINDS = {
    ".wav": ("Audio", "audio/wav"), ".mp3": ("Audio", "audio/mpeg"), ".ogg": ("Audio", "audio/ogg"), ".flac": ("Audio", "audio/flac"),
    ".png": ("Decal", "image/png"), ".jpg": ("Decal", "image/jpeg"), ".jpeg": ("Decal", "image/jpeg"), ".rbxm": ("Animation", "model/x-rbxm"),
}


def tool_upload(arguments):
    path = os.path.abspath(arguments["file"])
    kind = KINDS.get(os.path.splitext(path)[1].lower())
    if not kind:
        return extras.tool_upload(arguments)
    if not os.path.isfile(path):
        return text_result("no such file: " + path, True)
    studio_id = studio.pick(arguments.get("studio_id"))
    settings = config()
    creator = {"groupId": str(settings["group_id"])} if settings.get("group_id") else {"userId": str(settings["user_id"])} if settings.get("user_id") else None
    if not creator:
        return text_result("set group_id or user_id in ~/.studio-lite/config.json so uploads have an owner", True)
    name = arguments.get("name") or os.path.splitext(os.path.basename(path))[0].replace("_", " ")
    body = json.dumps({"request": {"assetType": kind[0], "displayName": name[:50], "description": name, "creationContext": {"creator": creator}}})
    text = text_of(studio.call("open_cloud_invoke", {
        "method": "POST", "endpoint": "/assets/v1/assets", "body": body,
        "files": [{"name": "fileContent", "path": path, "contentType": kind[1]}], "scopes": ["asset:read", "asset:write"]}, studio_id))
    operation = re.search(r'"operationId"\s*:\s*"([^"]+)"', text)
    if not operation:
        return text_result("upload failed: " + text[:400], True)
    for _ in range(40):
        time.sleep(1.5)
        poll = text_of(studio.call("open_cloud_invoke", {"method": "GET", "endpoint": f"/assets/v1/operations/{operation.group(1)}", "scopes": ["asset:read"]}, studio_id))
        if '"done":true' in poll.replace(" ", ""):
            asset = re.search(r'"assetId"\s*:\s*"?(\d+)', poll)
            state = re.search(r'"moderationState"\s*:\s*"(\w+)"', poll)
            return text_result(f"{kind[0]} {asset.group(1)} {state.group(1) if state else ''}" if asset else "failed: " + poll[:400], not asset)
    return text_result("still processing, operation " + operation.group(1), True)
