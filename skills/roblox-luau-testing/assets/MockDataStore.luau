--!strict
-- In-memory stand-in for a GlobalDataStore, for automated tests only.
-- Values are deep-copied on write and read, like real serialization, so tests catch
-- code that keeps references to stored tables. Failures, latency, lost responses, and repeated
-- UpdateAsync transforms can be scripted to test retry, locking, and idempotency.
-- It also refuses what a real store cannot keep (NaN, mixed or sparse tables, broken UTF-8),
-- because a mock that accepts them hides a save that fails in production.

export type Options = {
	latencySeconds: number?, -- yield before each call and before each response
	wait: ((seconds: number) -> ())?, -- defaults to task.wait; MockRoblox passes virtual time
	failNextCalls: number?, -- the next N calls error like a 5xx DataStore failure
	betweenTransforms: (() -> ())?, -- another server's write between the two runs of a transform
	repeatTransform: boolean?, -- UpdateAsync calls the transform twice, as Roblox may
}

export type MockDataStore = {
	data: { [string]: any },
	userIds: { [string]: { number } }, -- the ids each key is tagged with (UpdateAsync's 2nd result)
	calls: { { method: string, key: string } },
	failNext: (self: MockDataStore, count: number) -> (),
	-- The write lands but the caller gets an error: the case that turns a retry into a dupe.
	loseNextResponses: (self: MockDataStore, count: number) -> (),
	GetAsync: (self: MockDataStore, key: string) -> any,
	SetAsync: (self: MockDataStore, key: string, value: any) -> (),
	UpdateAsync: (self: MockDataStore, key: string, transform: (old: any, keyInfo: any) -> ...any) -> any,
	RemoveAsync: (self: MockDataStore, key: string) -> any,
}

-- Real stores keep JSON: string-keyed dictionaries or gapless arrays, never both in one table.
local function checkKeys(value: { [any]: any })
	local strings, numbers = 0, 0
	for key in value do
		if type(key) == "string" then
			strings += 1
		elseif type(key) == "number" then
			numbers += 1
		else
			error(`MockDataStore: invalid key type {type(key)}`, 0)
		end
	end
	if numbers > 0 and strings > 0 then
		error("MockDataStore: mixed table (string and number keys); real stores lose or reject it", 0)
	end
	for index = 1, numbers do
		if value[index] == nil then
			error("MockDataStore: array with gaps or numeric ids as keys; use tostring(id) keys", 0)
		end
	end
end

local function copy(value: any, depth: number): any
	assert(depth < 100, "MockDataStore: value nested too deeply or cyclic")
	local kind = type(value)
	if kind == "table" then
		checkKeys(value)
		local result = {}
		for key, inner in value do
			result[copy(key, depth + 1)] = copy(inner, depth + 1)
		end
		return result
	end
	if kind == "number" then
		assert(value == value and math.abs(value) ~= math.huge, "MockDataStore: cannot store NaN or infinity")
	elseif kind == "string" then
		assert(utf8.len(value), "MockDataStore: cannot store invalid UTF-8")
	else
		assert(kind == "nil" or kind == "boolean", "MockDataStore: cannot store " .. typeof(value))
	end
	return value
end

local function create(options: Options?): MockDataStore
	local settings: Options = options or {}
	local pendingFailures = settings.failNextCalls or 0
	local lostResponses = 0
	local store = { data = {}, userIds = {}, calls = {} } :: any

	local function pause()
		local latency = settings.latencySeconds
		if latency and latency > 0 then
			(settings.wait or task.wait)(latency)
		end
	end

	local function begin(method: string, key: string)
		store.calls[#store.calls + 1] = { method = method, key = key }
		pause()
		if pendingFailures > 0 then
			pendingFailures -= 1
			error(`502: mock {method} failure for {key}`, 0)
		end
	end

	-- After a write: the value is stored, the caller still has to hear about it.
	local function respond(method: string, key: string)
		pause()
		if lostResponses > 0 then
			lostResponses -= 1
			error(`504: mock {method} response lost for {key} (the write landed)`, 0)
		end
	end

	function store:failNext(count: number)
		pendingFailures += count
	end

	function store:loseNextResponses(count: number)
		lostResponses += count
	end

	function store:GetAsync(key: string): any
		begin("GetAsync", key)
		return copy(store.data[key], 0)
	end

	function store:SetAsync(key: string, value: any, userIds: { number }?)
		begin("SetAsync", key)
		store.data[key] = copy(value, 0)
		store.userIds[key] = userIds
		respond("SetAsync", key)
	end

	function store:UpdateAsync(key: string, transform: (old: any, keyInfo: any) -> ...any): any
		begin("UpdateAsync", key)
		local keyInfo = {
			GetUserIds = function(): { number }
				return store.userIds[key] or {}
			end,
			GetMetadata = function(): { [string]: any }
				return {}
			end,
		}
		if settings.repeatTransform or settings.betweenTransforms then
			transform(copy(store.data[key], 0), keyInfo) -- first run discarded, as on a real conflict retry
			if settings.betweenTransforms then
				settings.betweenTransforms()
			end
		end
		local result, userIds = transform(copy(store.data[key], 0), keyInfo)
		if result == nil then
			return nil -- returning nil cancels the write
		end
		local stored = copy(result, 0)
		store.data[key] = stored
		store.userIds[key] = userIds -- not returning them clears the tag, as in Roblox
		respond("UpdateAsync", key)
		return copy(stored, 0)
	end

	function store:RemoveAsync(key: string): any
		begin("RemoveAsync", key)
		local old = store.data[key]
		store.data[key] = nil
		store.userIds[key] = nil
		respond("RemoveAsync", key)
		return old
	end

	return store :: MockDataStore
end

return table.freeze({ new = create })
