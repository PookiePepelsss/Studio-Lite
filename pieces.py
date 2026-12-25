"""A finished mesh from a file into the game: preview next to the old one without uploading, upload once, swap in place.
The file is JSON: {"Piece": {"t": [[[x,y,z] x3], ...], "c": ["a83232", ...]}}, studs, one colour per triangle."""

import hashlib
import json
import os

import jobs
from core import config, long_string, run_luau, send_string, studio, text_result

BUILD = """
local A = game:GetService("AssetService")
local function build(D)
	local e, seen, tints = A:CreateEditableMesh(), {}, {}
	for i, hex in D.c do tints[i] = e:AddColor(Color3.fromHex(hex), 1) end
	local function vertex(p)
		local key = p.X .. "," .. p.Y .. "," .. p.Z
		if not seen[key] then seen[key] = e:AddVertex(p) end
		return seen[key]
	end
	for _, t in D.t do
		local p, q, r = Vector3.new(t[2], t[3], t[4]), Vector3.new(t[5], t[6], t[7]), Vector3.new(t[8], t[9], t[10])
		local a, b, c, up = vertex(p), vertex(q), vertex(r), (q - p):Cross(r - p)
		if a == b or b == c or a == c or up.Magnitude == 0 then continue end
		local face = e:AddTriangle(a, b, c)
		local n, tint = e:AddNormal(up.Unit), tints[t[1] + 1]
		e:SetFaceNormals(face, { n, n, n })
		e:SetFaceColors(face, { tint, tint, tint })
	end
	return e
end
"""
PREVIEW = BUILD + """
local old = workspace:FindFirstChild("StudioLitePreview") if old then old:Destroy() end
local model = Instance.new("Model") model.Name = "StudioLitePreview" model.Archivable = true
for _, D in HttpService:JSONDecode(%s) do
	local p = A:CreateMeshPartAsync(Content.fromObject(build(D)))
	p.Name, p.Anchored, p.CanCollide, p.Material, p.Color = D.name, true, false, Enum.Material.SmoothPlastic, Color3.new(1, 1, 1)
	p.CFrame = CFrame.new(D.m[1], 6000 + D.m[2], D.m[3]) p.Parent = model
end
model.Parent = workspace return 1"""
PREVIEW_END = 'local s = workspace:FindFirstChild("StudioLitePreview") if s then s:Destroy() end return 1'
UPLOAD = BUILD + """
local D = HttpService:JSONDecode(%s)[1]
local result, id = A:CreateAssetAsync(build(D), Enum.AssetType.Mesh, { Name = %s, Description = "", CreatorId = %d, CreatorType = Enum.AssetCreatorType.%s })
return result.Name .. " " .. tostring(id)"""
GATHER = """
local A = game:GetService("AssetService")
local model = Instance.new("Model") model.Name = "StudioLitePreview"
for _, D in HttpService:JSONDecode(%s) do
	local p
	for _ = 1, 12 do
		local ok, got = pcall(A.CreateMeshPartAsync, A, Content.fromAssetId(D.id), { CollisionFidelity = Enum.CollisionFidelity.Box })
		if ok then p = got break end
		task.wait(1)
	end
	assert(p, "mesh " .. D.id .. " does not load yet, try again")
	p.Name, p.Anchored, p.Material, p.Color = D.name, true, Enum.Material.SmoothPlastic, Color3.new(1, 1, 1)
	p.Size, p.CFrame = Vector3.new(unpack(D.size)), CFrame.new(D.m[1], 6000 + D.m[2], D.m[3]) p.Parent = model
end
model.Parent = workspace return 1"""
SWAP = """
local A, id, size, middle, targets, held, sink = game:GetService("AssetService"), %d, Vector3.new(%s), Vector3.new(%s), HttpService:JSONDecode(%s), %s, %s
local out, plans, was, meshes = {}, {}, {}, {}
local function refOf(t) return t:FindFirstChild("Handle") or t:FindFirstChild("Root") or (t:IsA("Model") and t.PrimaryPart) or t:FindFirstChildWhichIsA("BasePart", true) end
local function longest(v) return math.max(v.X, v.Y, v.Z) end
for _, name in targets do
	local t = path(name) assert(t, "not found: " .. name)
	local ref, seen = refOf(t), {} assert(ref, "no Root or Handle in " .. name)
	for _, d in t:GetDescendants() do if d:IsA("BasePart") and d.Transparency < 1 then seen[#seen + 1] = d end end
	assert(#seen == 1 and seen[1]:IsA("MeshPart"), f("%%s has %%d visible parts, swap needs exactly one MeshPart; use action=place", name, #seen))
	local d = seen[1]
	if not meshes[d.CollisionFidelity] then
		for _ = 1, 12 do
			local ok, p = pcall(A.CreateMeshPartAsync, A, Content.fromAssetId(id), { CollisionFidelity = d.CollisionFidelity })
			if ok then meshes[d.CollisionFidelity] = p break end
			task.wait(1)
		end
		assert(meshes[d.CollisionFidelity], "the new mesh does not load yet, try again")
	end
	local mesh = d.MeshId:match("%%d+") if mesh and mesh ~= tostring(id) then was[mesh] = true end
	plans[#plans + 1] = { t = t, ref = ref, d = d, name = name, mesh = mesh, at = ref.CFrame:ToObjectSpace(d.CFrame), size = d.Size, hand = not d.Anchored }
end
rec("new mesh " .. id, function()
	for n, plan in plans do
		local d, ref, first = plan.d, plan.ref, plans[1]
		local welds = {}
		for _, j in plan.t:GetDescendants() do if j:IsA("WeldConstraint") and j.Enabled and (j.Part0 == d or j.Part1 == d) then welds[#welds + 1] = j j.Enabled = false end end
		local times = if plan.hand then (held or longest(plan.size)) / longest(size) else 1
		local at
		if plan.hand then
			local lean = if n > 1 and first.mesh == plan.mesh then plan.at.Rotation * first.at.Rotation:Inverse() else CFrame.identity
			at = CFrame.new(plan.at.Position) * lean
			if d == ref and lean ~= CFrame.identity and not lean:FuzzyEq(CFrame.identity, 0.01) then out[#out + 1] = plan.name .. ": the Handle is the mesh itself, check that it is not turned in the hand" end
		else
			local reach = plan.at.RightVector:Abs() * plan.size.X + plan.at.UpVector:Abs() * plan.size.Y + plan.at.LookVector:Abs() * plan.size.Z
			local p = plan.at.Position
			at = CFrame.new(p.X, p.Y - reach.Y / 2 + size.Y / 2, p.Z)
			if sink ~= nil then at = CFrame.new(middle + Vector3.new(0, sink, 0)) end
		end
		d:ApplyMesh(meshes[d.CollisionFidelity])
		d.Size, d.TextureID, d.Color, d.Material = size * times, "", Color3.new(1, 1, 1), Enum.Material.SmoothPlastic
		if d ~= ref then d.CFrame = ref.CFrame * at end
		if plan.hand then d.CastShadow = false end
		for _, j in welds do j.Enabled = true end
		out[#out + 1] = f("%%s: %%.2f x %%.2f x %%.2f, old %%.2f x %%.2f x %%.2f", plan.name, d.Size.X, d.Size.Y, d.Size.Z, plan.size.X, plan.size.Y, plan.size.Z)
	end
end)
for _, root in { workspace, RS, SS } do for _, d in root:GetDescendants() do
	if d:IsA("MeshPart") and was[d.MeshId:match("%%d+") or ""] then out[#out + 1] = "old mesh still in " .. d:GetFullName() end
end end
return out"""


def load(file, only=None):
    """Pieces of the file, each centred: name, size, middle, colours and triangles as Studio wants them."""
    path = os.path.abspath(os.path.expanduser(file))
    if not os.path.isfile(path):
        raise ValueError("no such file: " + path)
    with open(path, encoding="utf-8") as handle:
        found = json.load(handle)
    out = []
    for name, piece in found.items():
        if only and name != only:
            continue
        if not isinstance(piece, dict) or not piece.get("t") or len(piece["t"]) != len(piece.get("c") or []):
            raise ValueError(f"{name} needs t (triangles) and c (one colour per triangle)")
        points = [point for triangle in piece["t"] for point in triangle]
        low, high = ([pick(p[k] for p in points) for k in range(3)] for pick in (min, max))
        middle = [(a + b) / 2 for a, b in zip(low, high)]
        colours = sorted(set(piece["c"]))
        rows = [[colours.index(c)] + [round(p[k] - middle[k], 4) for p in t for k in range(3)] for t, c in zip(piece["t"], piece["c"])]
        out.append({"name": name, "m": middle, "size": [b - a for a, b in zip(low, high)], "c": colours, "t": rows})
    if not out:
        raise ValueError(f"no piece {only}; the file has {', '.join(found)}" if only else "the file is empty")
    return path, out


def mark(piece):
    return hashlib.sha256(json.dumps([piece["c"], piece["t"]]).encode()).hexdigest()[:16]


def ids_of(path):
    try:
        with open(path + ".ids", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def packed(pieces, studio_id):
    slim = [{"name": p["name"], "m": p["m"], "c": p["c"], "t": p["t"]} for p in pieces]
    return send_string("pieces", json.dumps(slim, separators=(",", ":")), studio_id)


def preview(arguments, studio_id):
    _, pieces = load(arguments["file"], arguments.get("part"))
    ok, text, _ = run_luau(PREVIEW % packed(pieces, studio_id), studio_id=studio_id, exact=True)
    try:
        if not ok:
            return text_result(text, True)
        view = {"angles": arguments.get("angles") or ["corner", "front", "behind"], "same_size": False, "width": int(arguments.get("width", 300)), "zoom": False, "file": arguments.get("picture")}
        if arguments.get("target"):
            result = jobs.compare_pairs({**view, "pairs": [[arguments["target"], "workspace.StudioLitePreview"]]}, studio_id)
        else:
            result = {"content": jobs.sheets([("workspace.StudioLitePreview", "new")], view, studio_id), "isError": False}
    finally:
        run_luau(PREVIEW_END, studio_id=studio_id)
    for part in result["content"]:
        if part["type"] == "text":
            part["text"] = part["text"].replace("StudioLitePreview ", "")
    count = ", ".join(f"{p['name']} {len(p['t'])} triangles" for p in pieces)
    result["content"].insert(0, {"type": "text", "text": count + ", nothing uploaded"})
    return result


def upload(arguments, studio_id):
    path, pieces = load(arguments["file"], arguments.get("part"))
    settings = config()
    owner, kind = (settings["group_id"], "Group") if settings.get("group_id") else (settings.get("user_id"), "User")
    if not owner:
        return text_result("set group_id or user_id in ~/.studio-lite/config.json so uploads have an owner", True)
    known, lines, bad = ids_of(path), [], False
    for piece in pieces:
        had = known.get(piece["name"])
        if had and had["mark"] == mark(piece):
            lines.append(f"{piece['name']} {had['id']} (already uploaded)")
            continue
        name = (arguments.get("name") if len(pieces) == 1 else None) or piece["name"]
        ok, text, _ = run_luau(UPLOAD % (packed([piece], studio_id), long_string(name[:50]), int(owner), kind), studio_id=studio_id, exact=True, timeout=90)
        words = text.split()
        if not ok or len(words) < 2 or words[0] != "Success" or not words[1].isdigit():
            lines.append(f"{piece['name']} FAILED: {text[:300]}")
            bad = True
            continue
        known[piece["name"]] = {"id": int(words[1]), "mark": mark(piece)}
        with open(path + ".ids", "w", encoding="utf-8") as handle:
            json.dump(known, handle)
        lines.append(f"{piece['name']} {words[1]}")
    return text_result("\n".join(lines), bad)


def swap_set(arguments, studio_id, rows):
    """Several pieces: gathers the uploaded meshes in one model and lets action=place put it where the old parts were."""
    import models

    if arguments.get("held") is not None or arguments.get("sink") is not None:
        return text_result("held and sink work with one piece only", True)
    try:
        ok, text, _ = run_luau(GATHER % long_string(json.dumps(rows)), studio_id=studio_id, exact=True)
        if not ok:
            return text_result(text, True)
        return models.tool_model({**arguments, "action": "place", "target": "workspace.StudioLitePreview", "mode": "none", "studio_id": studio_id})
    finally:
        run_luau(PREVIEW_END, studio_id=studio_id)


def swap(arguments, studio_id):
    path, pieces = load(arguments["file"], arguments.get("part"))
    known = ids_of(path)
    late = [p["name"] for p in pieces if (known.get(p["name"]) or {}).get("mark") != mark(p)]
    if late:
        return text_result("not uploaded yet (or changed since): " + ", ".join(late) + "; action=upload first", True)
    if len(pieces) > 1:
        return swap_set(arguments, studio_id, [{"name": p["name"], "id": known[p["name"]]["id"], "m": p["m"], "size": p["size"]} for p in pieces])
    piece, had = pieces[0], known[pieces[0]["name"]]
    into = arguments["into"]
    numbers = [",".join(f"{v:.5f}" for v in piece[key]) for key in ("size", "m")]
    held, sink = (f"{float(arguments[key])}" if arguments.get(key) is not None else "nil" for key in ("held", "sink"))
    code = SWAP % (had["id"], *numbers, long_string(json.dumps([into] if isinstance(into, str) else into)), held, sink)
    ok, text, _ = run_luau(code, studio_id=studio_id, exact=True)
    return text_result(text, not ok)


ACTIONS = {"preview": preview, "upload": upload, "swap": swap}
