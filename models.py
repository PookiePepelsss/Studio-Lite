"""New models in one command: see what a pile of parts is, name and colour it, fit it to an old model, put it in the old one's place."""

import json

import jobs
import pieces
from core import long_string, run_luau, studio, text_result

PAINT = ("red ff0000", "green 00c000", "blue 0040ff", "yellow ffff00", "pink ff00ff", "cyan 00ffff", "orange ff8000", "white ffffff",
         "black 202020", "purple 8000ff", "lime 80ff80", "brown 804000", "teal 008080", "rose ff80a0")
SHARED = """
local function visible(root)
	local list = {}
	for _, d in { root, unpack(root:GetDescendants()) } do if d:IsA("BasePart") and d.Transparency < 1 and not d:IsA("Terrain") then list[#list + 1] = d end end
	return list
end
local function box(list, frame)
	local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
	for _, p in list do
		local at, h = frame:ToObjectSpace(p.CFrame), p.Size / 2
		local reach = at.RightVector:Abs() * h.X + at.UpVector:Abs() * h.Y + at.LookVector:Abs() * h.Z
		low, high = low:Min(at.Position - reach), high:Max(at.Position + reach)
	end
	return low, high
end
local function size3(v) return f("%.2f x %.2f x %.2f", v.X, v.Y, v.Z) end
local function groupsOf(root, gap)
	local loose, groups = {}, {}
	for _, child in root:GetChildren() do
		if child:IsA("BasePart") then if child.Transparency < 1 then loose[#loose + 1] = child end
		elseif #visible(child) > 0 then groups[#groups + 1] = { name = child.Name, model = child, parts = visible(child) } end
	end
	if #loose == 0 and #groups == 0 then loose = visible(root) end
	local lows, highs, parent = {}, {}, {}
	for i, p in loose do lows[i], highs[i] = box({ p }, CFrame.identity) parent[i] = i end
	local function top(i) while parent[i] ~= i do i = parent[i] end return i end
	for a = 1, #loose do for b = a + 1, #loose do
		local x, y = lows[a] - highs[b], lows[b] - highs[a]
		if math.max(x.X, x.Y, x.Z, y.X, y.Y, y.Z) < gap then parent[top(a)] = top(b) end
	end end
	local by = {}
	for i, p in loose do
		local key = top(i)
		if not by[key] then by[key] = { parts = {} } groups[#groups + 1] = by[key] end
		table.insert(by[key].parts, p)
	end
	for _, g in groups do g.low, g.high = box(g.parts, CFrame.identity) end
	table.sort(groups, function(a, b)
		local s, t = a.low + a.high, b.low + b.high
		if math.abs(s.X - t.X) > 0.5 then return s.X < t.X end
		return s.Z < t.Z
	end)
	for i, g in groups do g.name = g.name or "G" .. i end
	return groups
end
local function scaled(p, times, middle)
	local r = p.CFrame.Rotation
	p.Size = Vector3.new((r.RightVector * times).Magnitude * p.Size.X, (r.UpVector * times).Magnitude * p.Size.Y, (r.LookVector * times).Magnitude * p.Size.Z)
	p.CFrame = CFrame.new(middle + (p.Position - middle) * times) * r
end
local function factor(new, old, mode)
	local q = old / new
	if mode == "none" then return Vector3.one end
	if mode == "stretch" then return q end
	return Vector3.one * (if mode == "height" then q.Y elseif mode == "size" then math.min(q.X, q.Y, q.Z) else math.min(q.X, q.Z))
end
local function refOf(t)
	return t:FindFirstChild("Handle") or t:FindFirstChild("Root") or (t:IsA("Model") and t.PrimaryPart) or t:FindFirstChildWhichIsA("BasePart", true)
end
"""
RAW = SHARED.replace("%", "%%")
LOOK = RAW + """
local root, gap, paint = path(%s), %s, HttpService:JSONDecode(%s)
assert(root, "not found") local out, names = {}, {}
local folder = Instance.new("Folder") folder.Name = "StudioLiteLook" folder.Archivable = false
for i, g in groupsOf(root, gap) do
	local m = Instance.new("Model") m.Name = "L" .. i m.Parent = folder names[i] = { m.Name, g.name }
	out[#out + 1] = f("%%s: %%s, middle %%.1f %%.1f %%.1f", g.name, size3(g.high - g.low), ((g.low + g.high) / 2).X, ((g.low + g.high) / 2).Y, ((g.low + g.high) / 2).Z)
	for n, p in g.parts do
		local tint = paint[(n - 1) %% #paint + 1]:split(" ")
		out[#out + 1] = f("  %%s %%s #%%s %%s, %%s, low %%.2f%%s", tint[1], p.Name, p.Color:ToHex(), p.Material.Name, size3(p.Size), box({ p }, CFrame.identity).Y - g.low.Y, if p:IsA("MeshPart") and p.TextureID ~= "" then " textured" else "")
		local c = p:Clone() c:ClearAllChildren() c.Anchored = true c.Color = Color3.fromHex(tint[2]) c.Material = Enum.Material.SmoothPlastic
		if c:IsA("MeshPart") then c.TextureID = "" end c.Parent = m
	end
end
folder.Parent = workspace
return j({ names = names, text = table.concat(out, "\\n") })"""
LOOK_END = 'local s = workspace:FindFirstChild("StudioLiteLook") if s then s:Destroy() end return 1'
NAME = RAW + """
local root, gap, plan = path(%s), %s, HttpService:JSONDecode(%s)
assert(root, "not found") local out, left = {}, {} for k in plan do left[k] = true end
rec("name " .. root.Name, function()
	for _, g in groupsOf(root, gap) do
		local want = plan[g.name]
		if want then
			left[g.name] = nil
			local model = g.model
			if not model then model = Instance.new("Model") model.Parent = root for _, p in g.parts do p.Parent = model end end
			local todo = table.clone(want.parts or {})
			for _, p in g.parts do
				local new = want.parts and want.parts[p.Name]
				if new then
					todo[p.Name] = nil
					local words = new:split(" ")
					if words[2] then p.Color = Color3.fromHex(words[2]) end
					p.Material = if words[3] then (Enum.Material :: any)[words[3]] else Enum.Material.SmoothPlastic
					if words[1] ~= "" and words[1] ~= "-" then p.Name = words[1] end
				end
				p.Anchored = true
			end
			for name in todo do out[#out + 1] = "no part " .. name .. " in " .. g.name end
			model.Name = want.name or g.name
			out[#out + 1] = g.name .. " -> " .. model.Name .. ", " .. #g.parts .. " parts"
		end
	end
end)
for k in left do out[#out + 1] = "no group " .. k end
return out"""
FIT = RAW + """
local root, like, mode, modes = path(%s), path(%s), %s, HttpService:JSONDecode(%s)
assert(root and like, "not found") local jobsList, out = {}, {}
if refOf(like) and not like:IsA("Folder") then jobsList[1] = { root, like } else
	for _, child in root:GetChildren() do local old = like:FindFirstChild(child.Name) if old then jobsList[#jobsList + 1] = { child, old } else out[#out + 1] = child.Name .. ": no old one" end end
end
rec("fit " .. root.Name, function()
	local edge
	for _, job in jobsList do
		local new, old = job[1], job[2]
		local a, b = box(visible(old), refOf(old).CFrame) local list = visible(new) local low, high = box(list, CFrame.identity)
		local want, have = b - a, high - low
		if (want.X > want.Z) ~= (have.X > have.Z) then want = Vector3.new(want.Z, want.Y, want.X) end
		local times = factor(have, want, modes[new.Name] or mode) local middle = Vector3.new((low.X + high.X) / 2, low.Y, (low.Z + high.Z) / 2)
		for _, p in list do scaled(p, times, middle) end
		low, high = box(list, CFrame.identity)
		if #jobsList > 1 then
			edge = edge or low.Z
			for _, p in list do p.Position += Vector3.new(0, 0, edge - low.Z) end
			edge += high.Z - low.Z + 1.5
		end
		out[#out + 1] = f("%%s: %%s, old %%s", new.Name, size3(high - low), size3(want))
	end
end)
return out"""
PLACE = RAW + """
local source, targets, mode, turn, dry, force = path(%s), HttpService:JSONDecode(%s), %s, math.rad(%s), %s, %s
assert(source, "new model not found") local new, out, plans = visible(source), {}, {} assert(#new > 0, "nothing visible in the new model")
local spin = CFrame.Angles(0, turn, 0) local nlow, nhigh = box(new, spin:Inverse())
local first
for _, name in targets do
	local t = path(name) assert(t, "not found: " .. name)
	local ref = refOf(t) assert(ref, "no Root or Handle in " .. name)
	local old = {}
	for _, p in visible(t) do if p ~= ref then old[#old + 1] = p end end
	assert(ref.Transparency >= 1, name .. ": " .. ref.Name .. " itself is visible, make it a plain invisible part first")
	assert(#old > 0, "nothing visible to replace in " .. name)
	table.sort(old, function(a, b) return a.Size.Magnitude > b.Size.Magnitude end)
	for _, p in old do for _, d in p:GetDescendants() do
		if (d:IsA("Motor6D") or d:IsA("Light") or d:IsA("ParticleEmitter") or d:IsA("Attachment") or d:IsA("Sound") or d:IsA("BillboardGui") or d:IsA("SurfaceGui")) and not force then
			error(f("%%s: old part %%s holds %%s %%s, move it first or force=true drops it", name, p.Name, d.ClassName, d.Name))
		end
	end end
	local lean, big = CFrame.identity, old[1]
	if first and first.big:IsA("MeshPart") and big:IsA("MeshPart") and first.big.MeshId == big.MeshId then
		lean = ref.CFrame:ToObjectSpace(big.CFrame).Rotation * first.ref.CFrame:ToObjectSpace(first.big.CFrame).Rotation:Inverse()
	end
	local frame = ref.CFrame * lean local low, high = box(old, frame)
	local times = if first then first.times * (math.max(high.X - low.X, high.Y - low.Y, high.Z - low.Z) / first.long) else factor(nhigh - nlow, high - low, mode)
	local plan = { t = t, ref = ref, old = old, big = big, frame = frame, low = low, high = high, times = times, long = math.max(high.X - low.X, high.Y - low.Y, high.Z - low.Z) }
	first = first or plan plans[#plans + 1] = plan
	local now, was = (nhigh - nlow) * times, high - low
	out[#out + 1] = f("%%s: %%s, old %%s, %%d old part(s) out, %%d in%%s", name, size3(now), size3(was), #old, #new, if (now.X > now.Z * 1.1 and was.Z > was.X * 1.1) or (now.Z > now.X * 1.1 and was.X > was.Z * 1.1) then " LOOKS TURNED, try turn=90" else "")
end
if dry then return out end
rec("place " .. source.Name, function()
	for _, plan in plans do
		local ref, big = plan.ref, plan.big
		local held, home = not big.Anchored, big.Parent local solid, query, touch = big.CanCollide, big.CanQuery, big.CanTouch
		if home:IsDescendantOf(big) or home == big then home = ref end
		for _, p in plan.old do if home:IsDescendantOf(p) or home == p then home = ref end end
		local base = plan.frame * CFrame.new((plan.low.X + plan.high.X) / 2, plan.low.Y, (plan.low.Z + plan.high.Z) / 2)
		local middle = Vector3.new((nlow.X + nhigh.X) / 2, nlow.Y, (nlow.Z + nhigh.Z) / 2)
		for _, p in plan.old do p:Destroy() end
		for _, p in new do
			local c = p:Clone()
			for _, d in c:GetDescendants() do if d:IsA("JointInstance") or d:IsA("WeldConstraint") then d:Destroy() end end
			c.CFrame = CFrame.new(-middle) * spin * p.CFrame
			scaled(c, plan.times, Vector3.zero)
			c.CFrame = base * c.CFrame
			c.Anchored, c.CanCollide, c.CanQuery, c.CanTouch = not held, solid, query, touch
			c.CastShadow = not held and p.CastShadow and c.Size.Magnitude > 1.5
			c.Parent = home
			if held then
				c.Massless = true
				local w = Instance.new("WeldConstraint") w.Part0 = ref w.Part1 = c w.Parent = c
			end
		end
	end
end)
return out"""


def tool_model(arguments):
    """action look, name, fit or place for parts in Studio; preview, upload or swap for a mesh file."""
    action = arguments.get("action", "look")
    studio_id = studio.pick(arguments.get("studio_id"))
    if action in pieces.ACTIONS:
        return pieces.ACTIONS[action](arguments, studio_id)
    target = arguments["target"]
    gap = float(arguments.get("gap", 0.05))
    mode = arguments.get("mode", "fit")
    if mode not in ("fit", "height", "size", "stretch", "none"):
        return text_result("mode is fit, height, size, stretch or none (as it is)", True)
    if action == "look":
        run_luau(LOOK_END, studio_id=studio_id)
        try:
            ok, text, _ = run_luau(LOOK % (long_string(target), gap, long_string(json.dumps(PAINT))), studio_id=studio_id, exact=True)
            if not ok:
                return text_result(text, True)
            found = json.loads(text.strip())
            result = jobs.sheets([(f"workspace.StudioLiteLook.{name}", label) for name, label in found["names"]], arguments, studio_id)
        finally:
            run_luau(LOOK_END, studio_id=studio_id)
        return {"content": [{"type": "text", "text": found["text"]}] + result, "isError": False}
    if action == "name":
        code = NAME % (long_string(target), gap, long_string(json.dumps(arguments["groups"])))
    elif action == "fit":
        code = FIT % (long_string(target), long_string(arguments["like"]), long_string(mode), long_string(json.dumps(arguments.get("modes") or {"": "fit"})))
    elif action == "place":
        into = arguments["into"]
        code = PLACE % (long_string(target), long_string(json.dumps([into] if isinstance(into, str) else into)), long_string(mode),
                        float(arguments.get("turn", 0)), "true" if arguments.get("dry_run") else "false", "true" if arguments.get("force") else "false")
    else:
        return text_result("action is look, name, fit, place, preview, upload or swap", True)
    ok, text, _ = run_luau(code, studio_id=studio_id, exact=True)
    return text_result(text, not ok, int(arguments.get("max_chars", 6000)))
