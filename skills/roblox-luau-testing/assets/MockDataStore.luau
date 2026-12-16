--!strict
-- In-memory stand-in for a GlobalDataStore, for automated tests only.
-- Values are deep-copied on write and read, like real serialization, so tests catch
-- code that keeps references to stored tables. Failures, latency, and repeated
-- UpdateAsync transforms can be scripted to test retry, locking, and idempotency.

export type Options = {
	latencySeconds: number?, -- yield before each call (needs the task library)
	failNextCalls: number?, -- the next N calls error like a 5xx DataStore failure
	repeatTransform: boolean?, -- UpdateAsync calls the transform twice, as Roblox may
}

export type MockDataStore = {
	data: { [string]: any },
	calls: { { method: string, key: string } },
	failNext: (self: MockDataStore, count: number) -> (),
	GetAsync: (self: MockDataStore, key: string) -> any,
	SetAsync: (self: MockDataStore, key: string, value: any) -> (),
	UpdateAsync: (self: MockDataStore, key: string, transform: (old: any) -> any) -> any,
	RemoveAsync: (self: MockDataStore, key: string) -> any,
}

local function copy(value: any, depth: number): any
	assert(depth < 100, "MockDataStore: value nested too deeply or cyclic")
	local kind = type(value)
	if kind == "table" then
		local result = {}
		for key, inner in value do
			assert(type(key) == "string" or type(key) == "number", "MockDataStore: invalid key type " .. type(key))
			result[key] = copy(inner, depth + 1)
		end
		return result
	end
	assert(kind == "nil" or kind == "boolean" or kind == "number" or kind == "string", "MockDataStore: cannot store " .. typeof(value))
	return value
end

local function create(options: Options?): MockDataStore
	local settings: Options = options or {}
	local pendingFailures = settings.failNextCalls or 0
	local store = { data = {}, calls = {} } :: any

	local function begin(method: string, key: string)
		store.calls[#store.calls + 1] = { method = method, key = key }
		local latency = settings.latencySeconds
		if latency and latency > 0 then
			task.wait(latency)
		end
		if pendingFailures > 0 then
			pendingFailures -= 1
			error(`502: mock {method} failure for {key}`, 0)
		end
	end

	function store:failNext(count: number)
		pendingFailures += count
	end

	function store:GetAsync(key: string): any
		begin("GetAsync", key)
		return copy(store.data[key], 0)
	end

	function store:SetAsync(key: string, value: any)
		begin("SetAsync", key)
		store.data[key] = copy(value, 0)
	end

	function store:UpdateAsync(key: string, transform: (old: any) -> any): any
		begin("UpdateAsync", key)
		if settings.repeatTransform then
			transform(copy(store.data[key], 0)) -- first run discarded, as on a real conflict retry
		end
		local result = transform(copy(store.data[key], 0))
		if result == nil then
			return nil -- returning nil cancels the write
		end
		store.data[key] = copy(result, 0)
		return copy(result, 0)
	end

	function store:RemoveAsync(key: string): any
		begin("RemoveAsync", key)
		local old = store.data[key]
		store.data[key] = nil
		return old
	end

	return store :: MockDataStore
end

return table.freeze({ new = create })
