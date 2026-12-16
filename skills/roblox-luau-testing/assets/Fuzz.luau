--!strict
-- Hostile argument generator for remote-handler tests.
-- Every value here is something an exploiting client can send through a RemoteEvent.

local Fuzz = {}

-- Values a client can send that break naive handlers.
function Fuzz.values(): { any }
	local cyclic: { [string]: any } = {}
	cyclic.self = cyclic
	local deep: { [string]: any } = {}
	local cursor = deep
	for _ = 1, 200 do
		local nextLevel = {}
		cursor.next = nextLevel
		cursor = nextLevel
	end
	local list: { any } = {
		false,
		true,
		0,
		-1,
		-0,
		1.5,
		0 / 0, -- NaN
		math.huge,
		-math.huge,
		2 ^ 53,
		-(2 ^ 53),
		1e308,
		"",
		" ",
		"0",
		"-1",
		"nan",
		string.rep("A", 100000),
		"\0\255",
		{},
		{ 1, 2, 3 },
		{ [1] = 1, [3] = 3 },
		{ amount = -100, price = 0 },
		cyclic,
		deep,
		function() end,
	}
	-- Engine values only exist inside Roblox; skip them elsewhere (Lune).
	if typeof(Vector3) == "table" then
		list[#list + 1] = Vector3.new(0 / 0, math.huge, -math.huge)
		list[#list + 1] = Vector3.new(1e9, 1e9, 1e9)
		list[#list + 1] = CFrame.new()
		list[#list + 1] = Color3.new()
	end
	if typeof(Instance) == "table" then
		list[#list + 1] = Instance.new("Folder") -- wrong class, not in the world
		list[#list + 1] = Instance.new("Part")
		list[#list + 1] = workspace -- a real instance the handler must not accept blindly
	end
	return list
end

-- Argument lists: each value alone, plus wrong arities (none, many).
function Fuzz.argumentLists(expectedCount: number): { { any } }
	local lists: { { any } } = { {} }
	for _, value in Fuzz.values() do
		local args = table.create(math.max(expectedCount, 1), value)
		lists[#lists + 1] = args
	end
	lists[#lists + 1] = table.create(expectedCount + 5, 1)
	return lists
end

-- Calls handler(player, ...) with every hostile list.
-- Returns the inputs that made the handler error; a well-written handler returns an empty list.
function Fuzz.run(handler: (player: any, ...any) -> (), player: any, expectedCount: number): { { any } }
	local crashed: { { any } } = {}
	for _, args in Fuzz.argumentLists(expectedCount) do
		local ok = pcall(handler, player, table.unpack(args, 1, #args))
		if not ok then
			crashed[#crashed + 1] = args
		end
	end
	return crashed
end

return table.freeze(Fuzz)
