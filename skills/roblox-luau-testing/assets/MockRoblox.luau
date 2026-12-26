--!strict
-- A small fake of the Roblox server for tests outside Studio: players, remotes, the task library
-- on virtual time, DataStores, MemoryStore, MessagingService, teleports, and shutdown.
-- scripts/run_specs.py puts it in front of your modules, so unmodified server code runs in
-- the plain Luau CLI. Nothing here has physics, characters, or real limits: use Studio for those.
-- Time only moves when a test calls advance(), so a five minute lock expiry takes no real time.

local MockDataStore = require(script.Parent.MockDataStore)

type Sleeper = { at: number, order: number, thread: thread, args: { any } }

local state = {
	time = 0,
	order = 0,
	epoch = 1_700_000_000,
	sleepers = {} :: { [thread]: Sleeper },
	dead = {} :: { [thread]: boolean },
	errors = {} :: { string }, -- errors thrown inside spawned threads
	warnings = {} :: { string },
	closers = {} :: { () -> () },
	stores = {} :: { [string]: any },
	memory = {} :: { [string]: any },
	topics = {} :: { [string]: any },
	services = {} :: { [string]: any },
	storeOptions = {} :: any,
	localPlayer = nil :: any,
	memoryFailures = 0,
	guid = 0,
}

-- task library ---------------------------------------------------------------------------------

local function resume(thread: thread, ...: any)
	if state.dead[thread] or coroutine.status(thread) ~= "suspended" then
		return
	end
	local ok, err = coroutine.resume(thread, ...)
	if not ok then
		state.errors[#state.errors + 1] = tostring(err)
	end
end

local function sleep(thread: thread, seconds: number, ...: any)
	state.order += 1
	state.sleepers[thread] = { at = state.time + math.max(0, seconds), order = state.order, thread = thread, args = { ... } }
end

local function toThread(callback: any): thread
	return if type(callback) == "thread" then callback else coroutine.create(callback)
end

local taskLibrary = {}

function taskLibrary.spawn(callback: any, ...: any): thread
	local thread = toThread(callback)
	resume(thread, ...)
	return thread
end

function taskLibrary.defer(callback: any, ...: any): thread
	local thread = toThread(callback)
	sleep(thread, 0, ...)
	return thread
end

function taskLibrary.delay(seconds: number?, callback: any, ...: any): thread
	local thread = toThread(callback)
	sleep(thread, seconds or 0, ...)
	return thread
end

function taskLibrary.wait(seconds: number?): number
	local started = state.time
	-- Even wait(0) takes one frame, or a polling loop would never let time pass.
	sleep(coroutine.running(), math.max(seconds or 0, 1 / 60))
	coroutine.yield()
	return state.time - started
end

function taskLibrary.cancel(thread: thread)
	local status = coroutine.status(thread)
	assert(status == "suspended" or status == "dead", `cannot cancel a {status} thread`)
	state.sleepers[thread] = nil
	state.dead[thread] = true
end

-- instances and signals ------------------------------------------------------------------------

local instanceMarks: { [any]: boolean } = setmetatable({}, { __mode = "k" }) :: any
local connectionMarks: { [any]: boolean } = setmetatable({}, { __mode = "k" }) :: any
local enumMarks: { [any]: boolean } = setmetatable({}, { __mode = "k" }) :: any

local function newSignal(): any
	local handlers: { any } = {}
	local signal = {}
	function signal:Connect(callback: (...any) -> ()): any
		local connection = { Connected = true, callback = callback } :: any
		connectionMarks[connection] = true
		function connection:Disconnect()
			connection.Connected = false
			local index = table.find(handlers, connection)
			if index then
				table.remove(handlers, index)
			end
		end
		handlers[#handlers + 1] = connection
		return connection
	end
	function signal:Once(callback: (...any) -> ()): any
		local connection: any
		connection = signal:Connect(function(...: any)
			connection:Disconnect()
			callback(...)
		end)
		return connection
	end
	function signal:Wait(): ...any
		local thread = coroutine.running()
		signal:Once(function(...: any)
			resume(thread, ...)
		end)
		return coroutine.yield()
	end
	-- Test-side: run every handler in its own thread, as the engine does.
	function signal:Fire(...: any)
		for _, connection in table.clone(handlers) do
			if connection.Connected then
				taskLibrary.spawn(connection.callback, ...)
			end
		end
	end
	return signal
end

-- Remotes and bindables copy tables. Handlers that expect to share a table are bugs.
local function send(value: any): any
	if type(value) ~= "table" or instanceMarks[value] or enumMarks[value] then
		return value
	end
	local copy: { [any]: any } = {}
	for key, inner in value do
		copy[key] = send(inner)
	end
	return copy
end

local function sendAll(...: any): ...any
	local args = table.pack(...)
	for index = 1, args.n do
		args[index] = send(args[index])
	end
	return table.unpack(args, 1, args.n)
end

local function newInstance(className: string): any
	local children: { any } = {}
	local hidden: { [string]: any } = { Parent = nil }
	local attributes: { [string]: any } = {}
	local object = { ClassName = className, Name = className, Destroying = newSignal() } :: any
	instanceMarks[object] = true

	function object:IsA(name: string): boolean
		return name == className or name == "Instance"
	end
	function object:GetChildren(): { any }
		return table.clone(children)
	end
	function object:GetDescendants(): { any }
		local found: { any } = {}
		for _, child in children do
			found[#found + 1] = child
			for _, inner in child:GetDescendants() do
				found[#found + 1] = inner
			end
		end
		return found
	end
	function object:FindFirstChild(name: string): any
		for _, child in children do
			if child.Name == name then
				return child
			end
		end
		return nil
	end
	function object:FindFirstChildOfClass(name: string): any
		for _, child in children do
			if child.ClassName == name then
				return child
			end
		end
		return nil
	end
	function object:FindFirstAncestorOfClass(name: string): any
		local current = object.Parent
		while current and current.ClassName ~= name do
			current = current.Parent
		end
		return current
	end
	function object:WaitForChild(name: string, timeout: number?): any
		local deadline = state.time + (timeout or 5)
		while state.time <= deadline do
			local child = object:FindFirstChild(name)
			if child then
				return child
			end
			taskLibrary.wait()
		end
		return nil
	end
	function object:IsDescendantOf(ancestor: any): boolean
		local current = object.Parent
		while current do
			if current == ancestor then
				return true
			end
			current = current.Parent
		end
		return false
	end
	function object:GetFullName(): string
		local parent = object.Parent
		return if parent and parent.Name ~= "game" then `{parent:GetFullName()}.{object.Name}` else object.Name
	end
	function object:SetAttribute(name: string, value: any)
		attributes[name] = value
	end
	function object:GetAttribute(name: string): any
		return attributes[name]
	end
	function object:Destroy()
		object.Destroying:Fire()
		object.Parent = nil
		for _, child in table.clone(children) do
			child:Destroy()
		end
	end
	object.children = children

	if className == "BindableEvent" then
		object.Event = newSignal()
		function object:Fire(...: any)
			object.Event:Fire(sendAll(...))
		end
	elseif className == "RemoteEvent" or className == "UnreliableRemoteEvent" then
		object.OnServerEvent = newSignal()
		object.OnClientEvent = newSignal()
		object.sent = {} -- every FireClient, for assertions: { player, args }
		function object:FireServer(...: any)
			object.OnServerEvent:Fire(state.localPlayer, sendAll(...))
		end
		function object:FireClient(player: any, ...: any)
			object.sent[#object.sent + 1] = { player = player, args = { sendAll(...) } }
			if player == state.localPlayer then
				object.OnClientEvent:Fire(sendAll(...))
			end
		end
		function object:FireAllClients(...: any)
			for _, player in state.services.Players:GetPlayers() do
				object:FireClient(player, ...)
			end
		end
	end

	-- Parent is kept outside the table so that assigning it moves the instance between child lists.
	return setmetatable(object, {
		__index = hidden,
		__newindex = function(self: any, key: string, value: any)
			if key == "Parent" then
				local old = hidden.Parent
				if old then
					local index = table.find(old.children, self)
					if index then
						table.remove(old.children, index)
					end
				end
				hidden.Parent = value
				if value then
					value.children[#value.children + 1] = self
				end
			else
				rawset(self, key, value)
			end
		end,
	})
end

local instanceLibrary = { new = newInstance }

-- Any Enum.Type.Item exists and is always the same value; a typo is not caught here.
local enumLibrary = setmetatable({}, {
	__index = function(enums: any, typeName: string): any
		local enumType = setmetatable({ Name = typeName }, {
			__index = function(self: any, itemName: string): any
				local entry = { Name = itemName, EnumType = self }
				enumMarks[entry] = true
				rawset(self, itemName, entry)
				return entry
			end,
		})
		rawset(enums, typeName, enumType)
		return enumType
	end,
}) :: any

local function typeOf(value: any): string
	if instanceMarks[value] then
		return "Instance"
	elseif connectionMarks[value] then
		return "RBXScriptConnection"
	elseif enumMarks[value] then
		return "EnumItem"
	end
	return typeof(value)
end

-- vectors ----------------------------------------------------------------------------------------

-- Enough of Vector3 and CFrame for distances and pull-backs. This CFrame is a position only: code
-- that rotates needs Studio.
local vectorMeta: any = {}

local function newVector(x: number?, y: number?, z: number?): any
	return table.freeze(setmetatable({ X = x or 0, Y = y or 0, Z = z or 0 }, vectorMeta))
end

function vectorMeta.__index(self: any, key: string): any
	if key == "Magnitude" then
		return math.sqrt(self.X * self.X + self.Y * self.Y + self.Z * self.Z)
	elseif key == "Unit" then
		return self / self.Magnitude
	end
	return rawget(vectorMeta, key)
end
function vectorMeta.__add(a: any, b: any): any
	return newVector(a.X + b.X, a.Y + b.Y, a.Z + b.Z)
end
function vectorMeta.__sub(a: any, b: any): any
	return newVector(a.X - b.X, a.Y - b.Y, a.Z - b.Z)
end
function vectorMeta.__mul(a: any, b: any): any
	if type(a) == "number" then
		return newVector(a * b.X, a * b.Y, a * b.Z)
	elseif type(b) == "number" then
		return newVector(a.X * b, a.Y * b, a.Z * b)
	end
	return newVector(a.X * b.X, a.Y * b.Y, a.Z * b.Z)
end
function vectorMeta.__div(a: any, b: any): any
	return newVector(a.X / b, a.Y / b, a.Z / b)
end
function vectorMeta.__unm(a: any): any
	return newVector(-a.X, -a.Y, -a.Z)
end
function vectorMeta.__eq(a: any, b: any): boolean
	return a.X == b.X and a.Y == b.Y and a.Z == b.Z
end
function vectorMeta.Dot(a: any, b: any): number
	return a.X * b.X + a.Y * b.Y + a.Z * b.Z
end
function vectorMeta.Lerp(a: any, b: any, alpha: number): any
	return a + (b - a) * alpha
end

local vectorLibrary = { new = newVector, zero = newVector(), one = newVector(1, 1, 1) }
local frameLibrary = {
	new = function(position: any, y: number?, z: number?): any
		return table.freeze({ Position = if type(position) == "table" then position else newVector(position, y, z) })
	end,
}

-- services -------------------------------------------------------------------------------------

local gameObject = newInstance("DataModel")
gameObject.Name = "game"
gameObject.JobId = "mock-server"
gameObject.PlaceId = 1
gameObject.PrivateServerId = ""
gameObject.PrivateServerOwnerId = 0

local function service(name: string): any
	local created = newInstance(name)
	created.Parent = gameObject
	state.services[name] = created
	return created
end

local Players = service("Players")
Players.PlayerAdded = newSignal()
Players.PlayerRemoving = newSignal()
function Players:GetPlayers(): { any }
	return Players:GetChildren()
end
function Players:GetPlayerByUserId(userId: number): any
	for _, player in Players:GetChildren() do
		if player.UserId == userId then
			return player
		end
	end
	return nil
end

local RunService = service("RunService")
RunService.Heartbeat = newSignal()
function RunService:IsServer(): boolean
	return true
end
function RunService:IsClient(): boolean
	return state.localPlayer ~= nil
end

-- Just enough JSON for size checks and round trips.
local function encode(value: any): string
	if type(value) == "table" then
		local parts: { string } = {}
		if #value > 0 then
			for _, inner in value do
				parts[#parts + 1] = encode(inner)
			end
			return `[{table.concat(parts, ",")}]`
		end
		for key, inner in value do
			parts[#parts + 1] = `{encode(tostring(key))}:{encode(inner)}`
		end
		return "{" .. table.concat(parts, ",") .. "}"
	elseif type(value) == "string" then
		return '"' .. string.gsub(string.gsub(value, "\\", "\\\\"), '"', '\\"') .. '"'
	end
	return if value == nil then "null" else tostring(value)
end

local function decode(text: string): any
	local position = 1
	local function skip()
		position = string.find(text, "%S", position) or #text + 1
	end
	local parse: () -> any
	local function parseText(): string
		local out: { string } = {}
		position += 1
		while true do
			local character = string.sub(text, position, position)
			assert(character ~= "", "Can't parse JSON")
			position += 1
			if character == '"' then
				return table.concat(out)
			elseif character == "\\" then
				character = string.sub(text, position, position)
				position += 1
			end
			out[#out + 1] = character
		end
	end
	local function parseList(close: string, each: () -> ())
		position += 1
		skip()
		while string.sub(text, position, position) ~= close do
			each()
			skip()
			if string.sub(text, position, position) == "," then
				position += 1
				skip()
			end
			assert(position <= #text, "Can't parse JSON")
		end
		position += 1
	end
	function parse(): any
		skip()
		local character = string.sub(text, position, position)
		local result: any = {}
		if character == "{" then
			parseList("}", function()
				local key = parseText()
				skip()
				position += 1 -- the colon
				result[key] = parse()
			end)
			return result
		elseif character == "[" then
			parseList("]", function()
				result[#result + 1] = parse()
			end)
			return result
		elseif character == '"' then
			return parseText()
		end
		local word = string.match(text, "^[%w%.%+%-]+", position)
		assert(word, "Can't parse JSON")
		position += #word
		if word == "true" or word == "false" then
			return word == "true"
		elseif word == "null" then
			return nil
		end
		return assert(tonumber(word), "Can't parse JSON")
	end
	local result = parse()
	skip()
	assert(position > #text, "Can't parse JSON")
	return result
end

local HttpService = service("HttpService")
function HttpService:GenerateGUID(): string
	state.guid += 1
	return string.format("mock-guid-%04d", state.guid)
end
function HttpService:JSONEncode(value: any): string
	return encode(value)
end
function HttpService:JSONDecode(text: string): any
	return decode(text)
end

local function pagesOf(entries: { any }, size: number): any
	local page = 1
	local pages = { IsFinished = #entries <= size } :: any
	function pages:GetCurrentPage(): { any }
		return table.move(entries, (page - 1) * size + 1, math.min(page * size, #entries), 1, {})
	end
	function pages:AdvanceToNextPageAsync()
		page += 1
		pages.IsFinished = page * size >= #entries
	end
	return pages
end

local DataStoreService = service("DataStoreService")
local function openStore(name: string): any
	local store = state.stores[name]
	if not store then
		local options = table.clone(state.storeOptions)
		options.wait = taskLibrary.wait
		store = MockDataStore.new(options)
		state.stores[name] = store
	end
	return store
end
function DataStoreService:GetDataStore(name: string): any
	return openStore(name)
end
function DataStoreService:GetOrderedDataStore(name: string): any
	local store = openStore(`ordered:{name}`)
	function store:GetSortedAsync(ascending: boolean, pageSize: number): any
		assert(pageSize >= 1 and pageSize <= 100, "page size must be 1 to 100")
		local entries: { any } = {}
		for key, value in store.data do
			assert(value % 1 == 0, "OrderedDataStore values must be integers")
			entries[#entries + 1] = { key = key, value = value }
		end
		table.sort(entries, function(a: any, b: any): boolean
			if a.value ~= b.value then
				return if ascending then a.value < b.value else a.value > b.value
			end
			return a.key < b.key
		end)
		store.calls[#store.calls + 1] = { method = "GetSortedAsync", key = "" }
		return pagesOf(entries, pageSize)
	end
	return store
end

local function memoryCall()
	if state.memoryFailures > 0 then
		state.memoryFailures -= 1
		error("mock MemoryStore failure", 0)
	end
end

local function newMemoryMap(): any
	local entries: { [string]: { value: any, sortKey: any, expires: number } } = {}
	local map = { entries = entries } :: any
	local function live(key: string): any
		local entry = entries[key]
		if entry and entry.expires <= state.time then
			entries[key] = nil
			return nil
		end
		return entry
	end
	local function put(key: string, value: any, ttl: number, sortKey: any)
		assert(type(ttl) == "number" and ttl > 0, "MemoryStore writes need an expiration")
		assert(#encode(value) <= 32768, "MemoryStore value is over 32 KB")
		entries[key] = { value = send(value), sortKey = sortKey, expires = state.time + ttl }
	end
	function map:GetAsync(key: string): ...any
		memoryCall()
		local entry = live(key)
		if entry then
			return send(entry.value), entry.sortKey
		end
		return nil
	end
	function map:SetAsync(key: string, value: any, ttl: number, sortKey: any): boolean
		memoryCall()
		put(key, value, ttl, sortKey)
		return true
	end
	function map:UpdateAsync(key: string, transform: (any, any) -> ...any, ttl: number): any
		memoryCall()
		local entry = live(key)
		local value, sortKey = transform(if entry then send(entry.value) else nil, if entry then entry.sortKey else nil)
		if value == nil then
			return nil
		end
		put(key, value, ttl, sortKey)
		return value, sortKey
	end
	function map:RemoveAsync(key: string)
		memoryCall()
		entries[key] = nil
	end
	-- Sorted maps order by sort key, then by key. Bounds are exclusive.
	function map:GetRangeAsync(direction: any, count: number, lower: any, _upper: any): { any }
		memoryCall()
		assert(count >= 1 and count <= 200, "GetRangeAsync returns 1 to 200 items")
		local found: { any } = {}
		for key in table.clone(entries) do
			local entry = live(key)
			if entry then
				found[#found + 1] = { key = key, value = send(entry.value), sortKey = entry.sortKey }
			end
		end
		local function before(a: any, b: any): boolean
			if a.sortKey ~= b.sortKey then
				return (a.sortKey or -math.huge) < (b.sortKey or -math.huge)
			end
			return a.key < b.key
		end
		table.sort(found, before)
		local result: { any } = {}
		if direction.Name == "Descending" then
			for index = #found, math.max(1, #found - count + 1), -1 do
				result[#result + 1] = found[index]
			end
			return result
		end
		for _, item in found do
			if (lower == nil or before(lower, item)) and #result < count then
				result[#result + 1] = item
			end
		end
		return result
	end
	return map
end

local MemoryStoreService = service("MemoryStoreService")
local function openMap(kind: string, name: string): any
	local id = `{kind}:{name}`
	state.memory[id] = state.memory[id] or newMemoryMap()
	return state.memory[id]
end
function MemoryStoreService:GetHashMap(name: string): any
	return openMap("hash", name)
end
function MemoryStoreService:GetSortedMap(name: string): any
	return openMap("sorted", name)
end

local MessagingService = service("MessagingService")
local function topicSignal(topic: string): any
	state.topics[topic] = state.topics[topic] or newSignal()
	return state.topics[topic]
end
function MessagingService:SubscribeAsync(topic: string, callback: (any) -> ()): any
	return topicSignal(topic):Connect(callback)
end
function MessagingService:PublishAsync(topic: string, data: any)
	topicSignal(topic):Fire({ Data = send(data), Sent = state.epoch + state.time })
end

local TeleportService = service("TeleportService")
TeleportService.TeleportInitFailed = newSignal()
TeleportService.calls = {}
TeleportService.failNext = 0
function TeleportService:TeleportAsync(placeId: number, players: { any }, options: any)
	assert(#players >= 1 and #players <= 50, "TeleportAsync takes 1 to 50 players")
	if TeleportService.failNext > 0 then
		TeleportService.failNext -= 1
		error("mock teleport failure", 0)
	end
	TeleportService.calls[#TeleportService.calls + 1] = { placeId = placeId, players = table.clone(players), options = options }
end

for _, name in { "ReplicatedStorage", "ServerStorage", "ServerScriptService", "Workspace", "MarketplaceService", "TextService" } do
	service(name)
end

function gameObject:GetService(name: string): any
	return assert(state.services[name], `MockRoblox has no {name}: add it to MockRoblox.services in your spec`)
end
function gameObject:BindToClose(callback: () -> ())
	state.closers[#state.closers + 1] = callback
end

-- controls for specs ---------------------------------------------------------------------------

local MockRoblox = {
	game = gameObject,
	workspace = state.services.Workspace,
	task = taskLibrary,
	Instance = instanceLibrary,
	Enum = enumLibrary,
	typeof = typeOf,
	-- Plain tables: give workspace.Raycast and friends your own answers in the spec.
	RaycastParams = { new = function(): any
		return {}
	end },
	OverlapParams = { new = function(): any
		return {}
	end },
	Vector3 = vectorLibrary,
	CFrame = frameLibrary,
	services = state.services,
	errors = state.errors,
	warnings = state.warnings,
}

-- Collected instead of printed, so a spec can assert on them.
function MockRoblox.warn(...: any)
	local parts: { string } = {}
	for _, part in { ... } do
		parts[#parts + 1] = tostring(part)
	end
	state.warnings[#state.warnings + 1] = table.concat(parts, " ")
end

MockRoblox.os = {
	clock = function(): number
		return state.time
	end,
	time = function(): number
		return state.epoch + state.time // 1
	end,
	date = os.date,
}

-- Moves virtual time forward, waking every thread in order and firing Heartbeat at 60 Hz.
function MockRoblox.advance(seconds: number)
	local finish = state.time + seconds
	while true do
		local frameEnd = math.min(finish, state.time + 1 / 60)
		while true do
			local due: Sleeper? = nil
			for _, sleeper in state.sleepers do
				if sleeper.at <= frameEnd and (due == nil or sleeper.at < due.at or (sleeper.at == due.at and sleeper.order < due.order)) then
					due = sleeper
				end
			end
			if not due then
				break
			end
			state.sleepers[due.thread] = nil
			state.time = math.max(state.time, due.at)
			resume(due.thread, table.unpack(due.args))
		end
		state.time = frameEnd
		RunService.Heartbeat:Fire(1 / 60)
		if state.time >= finish then
			return
		end
	end
end

-- Runs a function that may yield and returns its results, moving time as needed.
function MockRoblox.run(callback: () -> ...any, limitSeconds: number?): ...any
	local results: any = nil
	local thread = taskLibrary.spawn(function()
		results = table.pack(callback())
	end)
	local deadline = state.time + (limitSeconds or 120)
	while results == nil and coroutine.status(thread) ~= "dead" and state.time < deadline do
		MockRoblox.advance(1 / 60)
	end
	if results == nil then
		error(state.errors[#state.errors] or "MockRoblox.run: still waiting at the time limit", 0)
	end
	return table.unpack(results, 1, results.n)
end

-- Joins a fake player. `kicks` records Kick messages; a kick makes the player leave.
function MockRoblox.addPlayer(userId: number): any
	local player = newInstance("Player")
	player.Name = `Player{userId}`
	player.UserId = userId
	player.kicks = {}
	function player:Kick(message: string?)
		player.kicks[#player.kicks + 1] = message or ""
		MockRoblox.removePlayer(player)
	end
	player.CharacterAdded = newSignal()
	player.CharacterRemoving = newSignal()
	player.Parent = Players
	Players.PlayerAdded:Fire(player)
	return player
end

-- Spawns a character: a Model with a Humanoid and a HumanoidRootPart. Move it with
-- root.Position = Vector3.new(...), as a client that owns its character would.
function MockRoblox.addCharacter(player: any, position: any?): any
	local character, humanoid, root = newInstance("Model"), newInstance("Humanoid"), newInstance("Part")
	character.Name, humanoid.Name, root.Name = player.Name, "Humanoid", "HumanoidRootPart"
	humanoid.Health, humanoid.WalkSpeed = 100, 16
	root.Position = position or newVector()
	function root:IsA(name: string): boolean
		return name == "BasePart" or name == "Part"
	end
	function character:PivotTo(frame: any)
		root.Position = frame.Position
	end
	humanoid.Parent, root.Parent = character, character
	character.Parent = state.services.Workspace
	player.Character = character
	player.CharacterAdded:Fire(character)
	return character, humanoid, root
end

function MockRoblox.removePlayer(player: any)
	if player.Parent == Players then
		Players.PlayerRemoving:Fire(player)
		player.Parent = nil
	end
end

-- Makes this player the client side: remotes they send and receive work in both directions.
function MockRoblox.setLocalPlayer(player: any)
	state.localPlayer = player
end

-- Everyone leaves, BindToClose runs, and after it returns (or after 30 s) the server is gone:
-- whatever was still in flight is lost, which is what shutdown tests need to catch.
function MockRoblox.shutdown(): number
	local started = state.time
	for _, player in Players:GetPlayers() do
		MockRoblox.removePlayer(player)
	end
	local remaining = #state.closers
	for _, callback in state.closers do
		taskLibrary.spawn(function()
			callback()
			remaining -= 1
		end)
	end
	while remaining > 0 and state.time - started < 30 do
		MockRoblox.advance(1 / 60)
	end
	table.clear(state.sleepers)
	return state.time - started
end

-- Options for stores opened after this call: latency, failures, repeated transforms.
function MockRoblox.setStoreOptions(options: MockDataStore.Options)
	state.storeOptions = options
end

function MockRoblox.failMemoryStore(count: number)
	state.memoryFailures += count
end

-- How many threads are still waiting: a leak check for loops that should have stopped.
function MockRoblox.waitingThreads(): number
	local count = 0
	for _ in state.sleepers do
		count += 1
	end
	return count
end

return MockRoblox
