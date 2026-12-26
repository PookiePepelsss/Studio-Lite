local HttpService = game:GetService("HttpService")
local ScriptEditorService = game:GetService("ScriptEditorService")
local __slEdits = {}
local __slSource = false
local RS, SS, SSS = game:GetService("ReplicatedStorage"), game:GetService("ServerStorage"), game:GetService("ServerScriptService")
local SP, Players, Lighting = game:GetService("StarterPlayer"), game:GetService("Players"), game:GetService("Lighting")
local V3, f = Vector3.new, string.format

local function path(value)
	if typeof(value) == "Instance" then return value end
	if type(value) ~= "string" then return nil end
	local node = game
	local rest = value:gsub("^game%.", "")
	local short = { RS = "ReplicatedStorage", SSS = "ServerScriptService", SS = "ServerStorage", SP = "StarterPlayer" }
	rest = rest:gsub("^(%u+)%f[%.%z]", short)
	rest = rest:gsub("^workspace%f[%.%z]", "Workspace")
	while rest ~= "" do
		local found = nil
		for _, child in node:GetChildren() do
			local name = child.Name
			if rest == name then
				found, rest = child, ""
				break
			elseif rest:sub(1, #name + 1) == name .. "." and (not found or #name > #found.Name) then
				found = child
			end
		end
		if not found then
			local ok, service = pcall(game.GetService, game, rest:match("^[^%.]+"))
			if node == game and ok and service then
				found = service
			else
				return nil
			end
		end
		if rest ~= "" then rest = rest:sub(#found.Name + 2) end
		node = found
	end
	return node
end

local function similar(names, wanted)
	local want, found = wanted:lower(), {}
	for name in names do
		local low = name:lower()
		local same = 0
		while same < math.min(#low, #want) and low:byte(same + 1) == want:byte(same + 1) do same += 1 end
		local tail = 0
		while tail < math.min(#low, #want) - same and low:byte(#low - tail) == want:byte(#want - tail) do tail += 1 end
		local score = (same + tail) / math.max(#low, #want)
		if low:find(want, 1, true) or want:find(low, 1, true) then score += 0.5 end
		if score >= 0.5 then found[#found + 1] = { name, score } end
	end
	table.sort(found, function(a, b) return a[2] > b[2] end)
	local out = {}
	for i = 1, math.min(5, #found) do out[i] = found[i][1] end
	return table.concat(out, ", ")
end

local function childNames(node)
	local names = {}
	for _, child in node:GetChildren() do names[child.Name] = true end
	return names
end

local function hint(message)
	local owner, wanted
	local missing, full = message:match('([%w_ %-]+) is not a valid member of %w+ "(.-)"')
	if missing then
		owner, wanted = path(full), missing:match("^%s*(.-)%s*$")
		wanted = wanted:match("([%w_%-]+)$") or wanted
	else
		local target = message:match("not found: (.+)$") or message:match("not a script: (.+)$")
		if not target then return message end
		local known = nil
		for at in (target .. "."):gmatch("()%.") do
			local node = path(target:sub(1, at - 1))
			if not node then
				wanted = target:sub(known and #known + 2 or 1, at - 1)
				break
			end
			known, owner = target:sub(1, at - 1), node
		end
		if not wanted then return message end
		owner = owner or game
	end
	if not owner then return message end
	local close = similar(childNames(owner), wanted)
	if close ~= "" then return ("%s\n%s has: %s"):format(message, owner:GetFullName(), close) end
	local count = #owner:GetChildren()
	local first = {}
	for i, child in owner:GetChildren() do
		if i > 8 then break end
		first[i] = child.Name
	end
	return ("%s\n%s has %d children%s"):format(message, owner:GetFullName(), count, if count > 0 then ": " .. table.concat(first, ", ") .. (if count > 8 then "..." else "") else "")
end

local function closest(source, old)
	local rows, best, score = {}, nil, 0
	for row in (source .. "\n"):gmatch("(.-)\n") do rows[#rows + 1] = row end
	for wanted in (old .. "\n"):gmatch("(.-)\n") do
		local words, total = {}, 0
		for word in wanted:gmatch("[%w_]+") do
			if not words[word] then words[word] = true total += 1 end
		end
		if total >= 2 then
			for i, row in rows do
				local hits, seen = 0, {}
				for word in row:gmatch("[%w_]+") do
					if words[word] and not seen[word] then seen[word] = true hits += 1 end
				end
				if hits / total > score then best, score = i, hits / total end
			end
			if score > 0.5 then break end
		end
	end
	if not best or score < 0.4 then return "" end
	local out = {}
	for i = math.max(1, best - 1), math.min(#rows, best + 3) do out[#out + 1] = i .. " " .. rows[i]:sub(1, 160) end
	return "\nclosest text in the script now:\n" .. table.concat(out, "\n")
end

local function script(target)
	local inst = path(target)
	assert(inst and inst:IsA("LuaSourceContainer"), "not a script: " .. tostring(target))
	__slSource = true
	return inst.Source, inst
end

local function src(target)
	return (script(target))
end

local function lines(target, first, last)
	local source = src(target)
	local out, n = {}, 0
	first = first or 1
	last = last or first + 79
	for line in (source .. "\n"):gmatch("(.-)\n") do
		n += 1
		if n >= first and n <= last then out[#out + 1] = n .. " " .. line end
		if n > last then break end
	end
	return table.concat(out, "\n")
end

local function rootOf(target)
	if target == nil then return game end
	local root = path(target)
	assert(root, "not found: " .. tostring(target))
	return root
end

local function scripts(root)
	local list, from = {}, rootOf(root)
	local all = from:GetDescendants()
	if from:IsA("LuaSourceContainer") then table.insert(all, 1, from) end
	for _, inst in all do
		if inst:IsA("LuaSourceContainer") then
			local full = inst:GetFullName()
			local dotted = full .. "."
			if not (full:find("rbxts_include", 1, true) or dotted:find("ReplicatedStorage.Icon.", 1, true) or dotted:find(".Cmdr.", 1, true)) then -- well-known libraries
				list[#list + 1] = inst
			end
		end
	end
	return list
end

local function grep(pattern, options)
	__slSource = true
	options = options or {}
	local plain = options.lua ~= true
	local limit = options.limit or 60
	local out = {}
	for _, inst in scripts(options.root) do
		local ok, source = pcall(function() return inst.Source end)
		if ok and source:find(pattern, 1, plain) then
			local n = 0
			for line in (source .. "\n"):gmatch("(.-)\n") do
				n += 1
				if line:find(pattern, 1, plain) then
					out[#out + 1] = inst:GetFullName() .. ":" .. n .. " " .. line:gsub("^%s+", ""):sub(1, options.width or 140)
					if #out >= limit then
						out[#out + 1] = "(limit " .. limit .. " reached)"
						return table.concat(out, "\n")
					end
				end
			end
		end
	end
	return #out > 0 and table.concat(out, "\n") or "(no matches)"
end

local function hash(text)
	local data = buffer.fromstring(text)
	local size = buffer.len(data)
	local h1, h2 = 5381, 52711
	local i = 0
	while i + 4 <= size do
		local word = buffer.readu32(data, i)
		h1 = (h1 * 33 + word) % 4294967291
		h2 = (h2 * 31 + word) % 4294967279
		i += 4
	end
	while i < size do
		local byte = buffer.readu8(data, i)
		h1 = (h1 * 33 + byte) % 4294967291
		h2 = (h2 * 31 + byte) % 4294967279
		i += 1
	end
	return ("%x%x%x"):format(size, h1, h2)
end

local function edit(target, replacements)
	local source, inst = script(target)
	local original = source
	for index, pair in replacements do
		local old, new, count = pair[1], pair[2], pair[3] or 1
		assert(type(old) == "string" and #old > 0, ("%s: replacement %d has empty old text"):format(inst.Name, index))
		assert(type(new) == "string", ("%s: replacement %d new text is not a string"):format(inst.Name, index))
		local found, at = 0, 1
		while true do
			local a, b = source:find(old, at, true)
			if not a then break end
			found += 1
			at = b + 1
		end
		assert(found == count, ("%s: replacement %d matched %d times, expected %d: %s"):format(inst.Name, index, found, count, old:sub(1, 60)) .. (if found == 0 then closest(source, old) else ""))
		local parts, pos = {}, 1
		while true do
			local a, b = source:find(old, pos, true)
			if not a then break end
			parts[#parts + 1] = source:sub(pos, a - 1)
			parts[#parts + 1] = new
			pos = b + 1
		end
		parts[#parts + 1] = source:sub(pos)
		source = table.concat(parts)
	end
	local okCompile, compiled, err = pcall(loadstring, source)
	if okCompile and not compiled then error(inst.Name .. " would not compile: " .. tostring(err)) end
	ScriptEditorService:UpdateSourceAsync(inst, function() return source end)
	local id = HttpService:GenerateGUID(false)
	_G.__slUndo = _G.__slUndo or {}
	_G.__slUndo[id] = { inst = inst, path = inst:GetFullName(), old = original }
	__slEdits[#__slEdits + 1] = { id = id, path = inst:GetFullName(), before = #original, after = #source, hash = hash(inst.Source) }
	return inst.Name .. ": " .. #replacements .. " edit(s) applied"
end

local function bounds(target, relativeTo)
	local inst = path(target)
	assert(inst, "not found: " .. tostring(target))
	local frame = relativeTo and path(relativeTo).CFrame or (inst:IsA("Model") and inst:GetPivot()) or inst.CFrame
	local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
	local list = inst:IsA("BasePart") and { inst } or {}
	for _, d in inst:GetDescendants() do
		if d:IsA("BasePart") and d.Transparency < 1 then list[#list + 1] = d end
	end
	for _, part in list do
		local half = part.Size / 2
		for _, sx in { -1, 1 } do
			for _, sy in { -1, 1 } do
				for _, sz in { -1, 1 } do
					local corner = frame:PointToObjectSpace((part.CFrame * CFrame.new(half.X * sx, half.Y * sy, half.Z * sz)).Position)
					low = low:Min(corner)
					high = high:Max(corner)
				end
			end
		end
	end
	local size = high - low
	return ("size (%.2f, %.2f, %.2f) min (%.2f, %.2f, %.2f) max (%.2f, %.2f, %.2f) parts %d"):format(size.X, size.Y, size.Z, low.X, low.Y, low.Z, high.X, high.Y, high.Z, #list)
end

local function tree(target, depth, limit)
	local root = path(target)
	assert(root, "not found: " .. tostring(target))
	depth = depth or 2
	limit = limit or 200
	local out = {}
	local function walk(node, level)
		if #out >= limit then return end
		local same, times = nil, 1
		for _, child in node:GetChildren() do
			if #out >= limit then
				out[#out + 1] = "(limit " .. limit .. " reached)"
				return
			end
			local note = child.ClassName
			if child:IsA("BasePart") then note ..= (" %s"):format(tostring(child.Size)) end
			if child:IsA("ValueBase") then note ..= " = " .. tostring((child :: any).Value) end
			local row = string.rep("  ", level) .. child.Name .. " [" .. note .. "]"
			local leaf = #child:GetChildren() == 0
			if leaf and row == same then
				times += 1
				out[#out] = row .. " x" .. times
				continue
			end
			same, times = if leaf then row else nil, 1
			out[#out + 1] = row
			if level + 1 < depth then walk(child, level + 1) end
		end
	end
	walk(root, 0)
	return table.concat(out, "\n")
end

local function j(value)
	local ok, text = pcall(HttpService.JSONEncode, HttpService, value)
	return ok and text or tostring(value)
end

local function count(target, className)
	local n = 0
	for _, d in rootOf(target):GetDescendants() do
		if not className or d:IsA(className) then n += 1 end
	end
	return n
end

local function rec(name, fn)
	local history = game:GetService("ChangeHistoryService")
	local id = history:TryBeginRecording(name)
	local result = table.pack(pcall(fn))
	if id then
		history:FinishRecording(id, if result[1] then Enum.FinishRecordingOperation.Commit else Enum.FinishRecordingOperation.Cancel)
	elseif result[1] then
		history:SetWaypoint(name)
	end
	if not result[1] then error(result[2], 0) end
	return table.unpack(result, 2, result.n)
end

local function parts(target, limit)
	local root = path(target)
	assert(root, "not found: " .. tostring(target))
	local assets = game:GetService("AssetService")
	local out, known, total, n = {}, {}, 0, 0
	for _, p in { root, unpack(root:GetDescendants()) } do
		if p:IsA("BasePart") then
			n += 1
			local note = ""
			if p:IsA("MeshPart") then
				if not known[p.MeshId] then
					local ok, mesh = pcall(assets.CreateEditableMeshAsync, assets, Content.fromUri(p.MeshId))
					known[p.MeshId] = if ok then #mesh:GetFaces() else -1
					if ok then mesh:Destroy() end
				end
				local faces = known[p.MeshId]
				if faces > 0 then total += faces end
				note = (" mesh %s t%s"):format(p.MeshId:match("%d+") or "-", if faces < 0 then "locked" else tostring(faces))
				if p.TextureID ~= "" then note ..= " tex " .. (p.TextureID:match("%d+") or "?") end
			end
			if p.Transparency > 0 then note ..= (" tr%.2f"):format(p.Transparency) end
			if n <= (limit or 60) then
				out[#out + 1] = ("%s %s %.2fx%.2fx%.2f%s"):format(p.Name, p.Color:ToHex(), p.Size.X, p.Size.Y, p.Size.Z, note)
			end
		end
	end
	return ("%d parts, %d triangles\n"):format(n, total) .. table.concat(out, "\n")
end

local function each(target, class, fn)
	local root = path(target)
	assert(root, "not found: " .. tostring(target))
	local out = {}
	for _, d in { root, unpack(root:GetDescendants()) } do
		if d:IsA(class) then
			local value = if fn then fn(d) else d:GetFullName()
			if value ~= nil then out[#out + 1] = value end
		end
	end
	return out
end

local function functions(source)
	local found, row = {}, 0
	for line in (source .. "\n"):gmatch("(.-)\n") do
		row += 1
		local indent, name = line:match("^(%s*)local function ([%w_]+)")
		if not name then indent, name = line:match("^(%s*)function ([%w_%.:]+)") end
		if not name then indent, name = line:match("^(%s*)[%a ]-([%w_%.]+) = function%f[%W]") end
		if name then found[#found + 1] = { name = name, indent = indent, first = row, text = line } end
	end
	return found
end

local function outline(target)
	local out = {}
	for _, item in functions(src(target)) do
		if #item.indent <= 1 then out[#out + 1] = item.first .. " " .. item.name end
	end
	return table.concat(out, "\n")
end

local function body(target, name)
	local source, picked = src(target), {}
	for _, item in functions(source) do
		if item.name == name or item.name:match("[%.:]([%w_]+)$") == name then picked[#picked + 1] = item end
	end
	if #picked == 0 then
		local names = {}
		for _, item in functions(source) do names[item.name:match("([%w_]+)$")] = true end
		error("no function " .. name .. "; similar: " .. similar(names, name), 0)
	end
	local out = {}
	for _, item in picked do
		local row, done = 0, false
		for line in (source .. "\n"):gmatch("(.-)\n") do
			row += 1
			if row >= item.first and not done then
				out[#out + 1] = row .. " " .. line
				if (row > item.first and line:match("^" .. item.indent .. "end%f[%W]")) or (row == item.first and line:match("%f[%w]end[%s,%)]*$")) then done = true end
			end
		end
	end
	return table.concat(out, "\n")
end

local function __slShow(value, depth)
	if type(value) ~= "table" then return tostring(value) end
	depth = depth or 0
	if depth > 3 then return "{...}" end
	local out = {}
	if #value > 0 then
		for _, item in value do out[#out + 1] = __slShow(item, depth + 1) end
		return table.concat(out, if depth == 0 then "\n" else " ")
	end
	for key, item in value do out[#out + 1] = tostring(key) .. "=" .. __slShow(item, depth + 1) end
	table.sort(out)
	return if #out == 0 then "{}" else table.concat(out, if depth == 0 then "\n" else " ")
end
