local HttpService = game:GetService("HttpService")
local ScriptEditorService = game:GetService("ScriptEditorService")
local __slEdits = {}

local function path(value)
	if typeof(value) == "Instance" then return value end
	if type(value) ~= "string" then return nil end
	local node = game
	local rest = value:gsub("^game%.", "")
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

local function script(target)
	local inst = path(target)
	assert(inst and inst:IsA("LuaSourceContainer"), "not a script: " .. tostring(target))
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

local function scripts(root)
	local list = {}
	for _, inst in (path(root) or game):GetDescendants() do
		if inst:IsA("LuaSourceContainer") then
			local full = inst:GetFullName()
			if not (full:find("rbxts_include", 1, true) or full:find("ReplicatedStorage.Icon", 1, true) or full:find("Cmdr", 1, true)) then
				list[#list + 1] = inst
			end
		end
	end
	return list
end

local function grep(pattern, options)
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
		assert(found == count, ("%s: replacement %d matched %d times, expected %d: %s"):format(inst.Name, index, found, count, old:sub(1, 60)))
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
	__slEdits[#__slEdits + 1] = { id = id, path = inst:GetFullName(), before = #original, after = #source }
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
		for _, child in node:GetChildren() do
			if #out >= limit then
				out[#out + 1] = "(limit " .. limit .. " reached)"
				return
			end
			local note = child.ClassName
			if child:IsA("BasePart") then note ..= (" %s"):format(tostring(child.Size)) end
			if child:IsA("ValueBase") then note ..= " = " .. tostring((child :: any).Value) end
			out[#out + 1] = string.rep("  ", level) .. child.Name .. " [" .. note .. "]"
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

local function count(target, className)
	local n = 0
	for _, d in (path(target) or game):GetDescendants() do
		if not className or d:IsA(className) then n += 1 end
	end
	return n
end
