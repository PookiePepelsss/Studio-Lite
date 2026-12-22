"""Whole jobs in one call: compare things side by side, find an asset everywhere, replace it everywhere, upload any file."""

import json
import math
import os
import re
import time

import extras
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
	local at = V3(index * 400, 5000, 0)
	model:TranslateBy(at - model:GetBoundingBox().Position)
	local _, now = model:GetBoundingBox()
	out[index] = { at.X, at.Y, at.Z, now.Magnitude / 2, size.X, size.Y, size.Z }
end
folder.Parent = workspace
return j(out)"""
CLEAR = 'local s = workspace:FindFirstChild("StudioLiteStage") if s then s:Destroy() end return 1'


def tool_compare(arguments):
    from PIL import Image, ImageDraw, ImageFont

    studio_id = studio.pick(arguments.get("studio_id"))
    items = list(arguments["items"])[:16]
    angles = [a for a in (arguments.get("angles") or ["corner"]) if a in DIRECTIONS][:4] or ["corner"]
    same = arguments.get("same_size", True)
    names = "{" + ",".join(long_string(i) for i in items) + "}"
    ok, text, _ = run_luau(STAGE % (names, "true" if same else "false"), studio_id=studio_id, exact=True)
    if not ok:
        run_luau(CLEAR, studio_id=studio_id)
        return text_result(text, True)
    boxes = json.loads(text.strip().splitlines()[0])
    try:
        time.sleep(float(arguments.get("settle", 3)))
        reach = max(b[3] for b in boxes)
        width = int(arguments.get("width", 300))
        columns = len(angles) if len(angles) > 1 else min(4, len(items))
        rows = len(items) if len(angles) > 1 else -(-len(items) // columns)
        page = Image.new("RGB", (columns * width, rows * (width + 20)), (24, 26, 30))
        draw = ImageDraw.Draw(page)
        font = ImageFont.load_default(14)
        for i, box in enumerate(boxes):
            for a, angle in enumerate(angles):
                direction = DIRECTIONS[angle]
                length = math.sqrt(sum(v * v for v in direction))
                distance = max(box[3] if same else reach, 0.2) / math.sin(extras.HALF_FOV) * 0.95
                shot = extras.picture(studio_id, "Edit", [box[k] + direction[k] / length * distance for k in range(3)], box[:3])
                side = min(shot.size)
                left, top = (shot.width - side) // 2, (shot.height - side) // 2
                cell = shot.crop((left, top, left + side, top + side)).resize((width, width), Image.LANCZOS)
                column, row = (a, i) if len(angles) > 1 else (i % columns, i // columns)
                page.paste(cell, (column * width, row * (width + 20)))
                label = items[i].split(".")[-1] + (" " + angle if len(angles) > 1 else "")
                draw.text((column * width + 4, row * (width + 20) + width + 2), label[-width // 8:], fill=(235, 235, 235), font=font)
    finally:
        run_luau(CLEAR, studio_id=studio_id)
    if arguments.get("file"):
        page.save(os.path.abspath(arguments["file"]))
    sizes = "\n".join(f"{n.split('.')[-1]} {b[4]:.2f} x {b[5]:.2f} x {b[6]:.2f}" for n, b in zip(items, boxes))
    return {"content": [{"type": "text", "text": sizes}, extras.encode(page)], "isError": False}


FIND = """
local id = %s
local found, scripts = {}, {}
for _, root in { workspace, RS, SSS, SS, SP, Lighting, game:GetService("StarterGui"), game:GetService("StarterPack"), game:GetService("SoundService"), game:GetService("ReplicatedFirst") } do
	for _, d in root:GetDescendants() do
		if d:IsA("LuaSourceContainer") then
			if d.Source:find(id, 1, true) then scripts[#scripts + 1] = d end
		else
			for _, name in { "MeshId", "TextureID", "TextureId", "Texture", "SoundId", "AnimationId", "Image", "ColorMap", "Graphic", "SkyboxBk" } do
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


def tool_uses(arguments):
    code = FIND % long_string(digits(arguments["id"])) + """
local out = {}
local ok, info = pcall(game:GetService("MarketplaceService").GetProductInfoAsync, game:GetService("MarketplaceService"), tonumber(id))
out[1] = if ok then f("%s by %s (%s), %d objects, %d scripts", info.Name, info.Creator.Name, tostring(info.Creator.CreatorTargetId), #found, #scripts) else f("%d objects, %d scripts", #found, #scripts)
for _, item in found do
	local d = item[1]
	out[#out + 1] = d:GetFullName() .. " " .. item[2] .. (if d:IsA("MeshPart") then f(" %.2f,%.2f,%.2f", d.Size.X, d.Size.Y, d.Size.Z) else "")
end
for _, s in scripts do
	for n, line in s.Source:split("\\n") do if line:find(id, 1, true) then out[#out + 1] = f("%s:%d %s", s:GetFullName(), n, line:sub(1, 140)) end end
end
return out"""
    ok, text, _ = run_luau(code, studio_id=studio.pick(arguments.get("studio_id")), exact=True)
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
if dry then return f("would change %%d objects", #found) end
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
		out[#out + 1] = d:GetFullName() .. " " .. name
	end
end)
for _, s in scripts do
	local _, n = s.Source:gsub(id, "")
	out[#out + 1] = edit(s, { { id, new, n } })
end
return f("%%d objects, %%d scripts", #found, #scripts), out"""


def tool_swap(arguments):
    keep = arguments.get("keep", "size")
    if keep not in ("size", "height", "new"):
        return text_result("keep is size, height or new", True)
    code = FIND % long_string(digits(arguments["old"])) + SWAP % (long_string(digits(arguments["new"])), long_string(keep), "true" if arguments.get("dry_run") else "false")
    ok, text, _ = run_luau(code, studio_id=studio.pick(arguments.get("studio_id")), exact=True)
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
