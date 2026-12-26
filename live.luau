local SLOut = script:WaitForChild("Out") :: any
local RS, SSS, SS = game:GetService("ReplicatedStorage"), game:GetService("ServerScriptService"), game:GetService("ServerStorage")
local Players, HttpService = game:GetService("Players"), game:GetService("HttpService")
local V3, f = Vector3.new, string.format
local me = Players.LocalPlayer or Players:GetPlayers()[1]
local store = (shared :: any).__sl or { seen = {}, on = {} }
;(shared :: any).__sl = store
local function path(where: any): any
	if typeof(where) == "Instance" then return where end
	local at: any = game
	local short: any = { RS = RS, SS = SS, SSS = SSS, SP = game:GetService("StarterPlayer"), workspace = workspace }
	for name in string.gmatch(where, "[^%.]+") do
		if name ~= "game" then
			local nextOne = if at == game then short[name] or game:FindFirstChild(name) or select(2, pcall(game.GetService, game, name)) else at:FindFirstChild(name)
			if typeof(nextOne) ~= "Instance" then nextOne = nil end
			if not nextOne then error(name .. " not found in " .. at:GetFullName(), 0) end
			at = nextOne
		end
	end
	return at
end
local function mod(where: any): any
	return (require :: any)(path(where))
end
local function show(value: any, depth: number?): string
	local level = depth or 0
	if type(value) == "string" then return if level > 0 then '"' .. value .. '"' else value end
	if type(value) ~= "table" then return tostring(value) end
	if level > 2 then return "{...}" end
	local out, n = {}, 0
	for key, item in value do
		n += 1
		if n > (if level == 0 then 200 else 12) then out[#out + 1] = "..." break end
		out[#out + 1] = (if type(key) == "number" then "" else tostring(key) .. "=") .. (if level == 0 and type(item) == "string" then item else show(item, level + 1))
	end
	return if level == 0 then table.concat(out, "\n") else "{" .. table.concat(out, ", ") .. "}"
end
local function watch(where: any, name: string, only: ((...any) -> boolean)?)
	local module = mod(where)
	local original = module[name]
	assert(type(original) == "function", name .. " is not a function of that module")
	local id = path(where).Name .. "." .. name
	if store.on[id] then return id .. " already watched" end
	local function wrapped(...)
		if only and not only(...) then return original(...) end
		local began = os.clock()
		local got = table.pack(xpcall(original, function(problem) return tostring(problem) .. "\n" .. debug.traceback("", 2) end, ...))
		local args = table.pack(...)
		for i = 1, args.n do args[i] = show(args[i], 1) end
		local back = {}
		for i = 2, got.n do back[#back + 1] = show(got[i], 1) end
		local from = string.match(debug.traceback("", 2), "([%w_]+:%d+)") or "?"
		if #store.seen < 500 then
			store.seen[#store.seen + 1] = f("%s(%s) %s %s  %.2fms from %s", id, table.concat(args, ", "), if got[1] then "->" else "ERROR", table.concat(back, ", "), (os.clock() - began) * 1000, from)
		end
		if not got[1] then error(got[2], 0) end
		return table.unpack(got, 2, got.n)
	end
	module[name] = wrapped
	store.on[id] = function() if module[name] == wrapped then module[name] = original end end
	return "watching " .. id
end
local function seen(keep: boolean?): any
	local list = store.seen
	if not keep then store.seen = {} end
	return if #list == 0 then "no calls yet" else list
end
local function unwatch()
	for id, restore in store.on do restore() store.on[id] = nil end
	return "stopped"
end
local got = table.pack(xpcall(function(): ...any
