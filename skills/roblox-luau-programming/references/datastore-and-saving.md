# DataStores, saving and loading

Contents: record shape · flow · worked module · wiring · receipts · migrations · budgets · ProfileStore.

## Rules

The eleven always-on DataStore rules are in `SKILL.md`; the module below implements all of them.

## Record shape

```
{ data = { schemaVersion, coins, inventory, receipts, ...unknown fields kept }, lock = { jobId, time } | nil }
```

## Flow

Join: reserve session slot before any yield, `UpdateAsync` to take the lock (wait and retry while another server holds a fresh lock), migrate, reconcile, validate, set `loaded`, start autosave. Leave: cancel autosave, final write with lock release. Shutdown: release every session in parallel, wait for all (bounded under the 30 s limit).

## Worked module

Depends on stable Luau plus `const` bindings (use `local` if `const` is rejected) and `if local` in one spot (replace with a nil check if off). No Studio beta features.

```lua
--!strict
-- ServerScriptService/Server/PlayerData.luau
local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")

export type PlayerData = {
	schemaVersion: number,
	coins: number,
	inventory: { [string]: number },
	receipts: { [string]: number },
}

export type ReceiptInfo = {
	PurchaseId: string,
	PlayerId: number,
	ProductId: number,
}

type Lock = { jobId: string, time: number }
type Record = { data: PlayerData?, lock: Lock? }

type Session = {
	key: string,
	data: PlayerData,
	loaded: boolean,
	saving: boolean,
	autosave: thread?,
}

type AcquireResult = {
	status: "ok" | "locked" | "failed",
	data: PlayerData?,
}

local store = DataStoreService:GetDataStore("PlayerData_v1")
local sessions: { [Player]: Session } = {}
local loadedEvent = Instance.new("BindableEvent")

-- migrations[n]: version n to n + 1
local migrations: { [number]: (data: { [string]: any }) -> () } = {
	[1] = function(data)
		data.coins = data.gold or 0
		data.gold = nil
	end,
}

local function latestVersion(): number
	return #migrations + 1
end

local function newTemplate(): PlayerData
	return {
		schemaVersion = latestVersion(),
		coins = 0,
		inventory = {},
		receipts = {},
	}
end

local function deepCopy<T>(value: T): T
	if type(value) ~= "table" then
		return value
	end
	local copy = {}
	for key, inner in value :: any do
		copy[key] = deepCopy(inner)
	end
	return copy :: any
end

local function reconcile(target: { [any]: any }, template: { [any]: any })
	for key, defaultValue in template do
		local current = target[key]
		if current == nil then
			target[key] = deepCopy(defaultValue)
		elseif type(defaultValue) == "table" and type(current) == "table" then
			reconcile(current, defaultValue)
		end
	end
end

local function migrate(data: { [string]: any }): boolean
	local version = data.schemaVersion
	if type(version) ~= "number" or version < 1 or version > latestVersion() then
		return false -- unknown or newer than this server understands: do not touch it
	end
	while version < latestVersion() do
		migrations[version](data)
		version += 1
		data.schemaVersion = version
	end
	return true
end

local function isValid(data: PlayerData): boolean
	local coins = data.coins
	if type(coins) ~= "number" or coins ~= coins or coins < 0 or coins > 1e12 then
		return false
	end
	if type(data.inventory) ~= "table" or type(data.receipts) ~= "table" then
		return false
	end
	for itemId, count in data.inventory do
		if type(itemId) ~= "string" or type(count) ~= "number" or count < 0 or count > 1e6 then
			return false
		end
	end
	return true
end

local function retry<T>(maxAttempts: number, operation: () -> T): (boolean, T?)
	for attempt = 1, maxAttempts do
		local ok, result = pcall(operation)
		if ok then
			return true, result
		end
		warn(`DataStore attempt {attempt}/{maxAttempts} failed: {result}`)
		if attempt < maxAttempts then
			task.wait(math.min(2 ^ attempt, 30) + math.random())
		end
	end
	return false, nil
end

local function acquire(key: string): AcquireResult
	const lockExpirySeconds = 300
	local jobId = game.JobId
	local blocked = false
	local acquired: PlayerData? = nil

	local ok = retry(5, function()
		return store:UpdateAsync(key, function(old: Record?)
			blocked = false
			local now = os.time()
			if old and old.lock and old.lock.jobId ~= jobId and now - old.lock.time < lockExpirySeconds then
				blocked = true
				return nil -- cancels the update; the other server's record is untouched
			end
			local record: Record = old or {}
			record.lock = { jobId = jobId, time = now }
			acquired = record.data
			return record
		end)
	end)

	if not ok then
		return { status = "failed", data = nil }
	end
	if blocked then
		return { status = "locked", data = nil }
	end
	return { status = "ok", data = acquired }
end

local function unlock(key: string)
	local jobId = game.JobId
	retry(5, function()
		return store:UpdateAsync(key, function(old: Record?)
			if not old or not old.lock or old.lock.jobId ~= jobId then
				return nil
			end
			old.lock = nil
			return old
		end)
	end)
end

local function write(session: Session, releaseLock: boolean): boolean
	if not session.loaded then
		return false
	end
	if not isValid(session.data) then
		warn(`Refusing to save invalid data for {session.key}`)
		return false
	end
	-- The in-flight request and the final save must not interleave. No signal exists
	-- for "request finished", so wait on the flag (short, bounded by request time).
	while session.saving do
		task.wait(0.1)
	end
	session.saving = true

	local jobId = game.JobId
	local snapshot = deepCopy(session.data)
	local lostLock = false
	local ok = retry(5, function()
		return store:UpdateAsync(session.key, function(old: Record?)
			lostLock = false
			if old and old.lock and old.lock.jobId ~= jobId then
				lostLock = true -- another server took over: never overwrite its data
				return nil
			end
			local record: Record = old or {}
			record.data = snapshot
			record.lock = if releaseLock then nil else { jobId = jobId, time = os.time() }
			return record
		end)
	end)

	session.saving = false
	return ok and not lostLock
end

local function release(player: Player)
	local session = sessions[player]
	if not session then
		return
	end
	sessions[player] = nil
	if session.autosave and session.autosave ~= coroutine.running() then
		task.cancel(session.autosave)
	end
	if session.loaded then
		write(session, true)
	end
end

local function startAutosave(player: Player, session: Session)
	const intervalSeconds = 120
	session.autosave = task.spawn(function()
		task.wait(math.random(10, 60)) -- stagger so servers do not save in lockstep
		while sessions[player] == session do
			write(session, false)
			task.wait(intervalSeconds + math.random(0, 30))
		end
	end)
end

local function onPlayerAdded(player: Player)
	if sessions[player] then
		return
	end
	local key = "Player_" .. player.UserId
	-- Reserve the slot before any yield so a duplicate event cannot start a second load.
	local session: Session = { key = key, data = newTemplate(), loaded = false, saving = false, autosave = nil }
	sessions[player] = session

	local result = acquire(key)
	for _ = 1, 4 do
		if result.status ~= "locked" or sessions[player] ~= session then
			break
		end
		task.wait(6) -- the previous server is usually mid-teleport and about to release
		result = acquire(key)
	end

	if sessions[player] ~= session then
		-- left during the load; the lock may have been taken after PlayerRemoving ran
		if result.status == "ok" then
			unlock(key)
		end
		return
	end
	if result.status ~= "ok" then
		sessions[player] = nil
		player:Kick("Could not load your data. Please rejoin in a minute.")
		return
	end

	local data = result.data or newTemplate()
	if not migrate(data :: any) then
		sessions[player] = nil
		unlock(key)
		player:Kick("Your data could not be read. Please contact support.")
		return
	end
	reconcile(data :: any, newTemplate() :: any)
	if not isValid(data) then
		sessions[player] = nil
		unlock(key)
		player:Kick("Your data could not be read. Please contact support.")
		return
	end

	session.data = data
	session.loaded = true
	startAutosave(player, session)
	loadedEvent:Fire(player, data)
end

local function get(player: Player): PlayerData?
	local session = sessions[player]
	if session and session.loaded then
		return session.data
	end
	return nil
end

-- `grant` must not yield: the grant and the receipt entry then land together,
-- and the single write below persists both in one UpdateAsync.
local function processReceipt(
	info: ReceiptInfo,
	grant: (player: Player, data: PlayerData, productId: number) -> boolean
): Enum.ProductPurchaseDecision
	local notYet = Enum.ProductPurchaseDecision.NotProcessedYet
	local player = Players:GetPlayerByUserId(info.PlayerId)
	if not player then
		return notYet
	end
	local session = sessions[player]
	if not session or not session.loaded then
		return notYet
	end
	if session.data.receipts[info.PurchaseId] == nil then
		if not grant(player, session.data, info.ProductId) then
			return notYet
		end
		session.data.receipts[info.PurchaseId] = os.time()
	end
	-- A retry after a failed write finds the receipt in memory and only re-attempts the save.
	if not write(session, false) then
		return notYet
	end
	return Enum.ProductPurchaseDecision.PurchaseGranted
end

local function start()
	Players.PlayerAdded:Connect(onPlayerAdded)
	Players.PlayerRemoving:Connect(release)
	for _, player in Players:GetPlayers() do
		task.spawn(onPlayerAdded, player)
	end

	game:BindToClose(function()
		local pending = 0
		local finished = false
		local done = Instance.new("BindableEvent")
		local function finish()
			if not finished then
				finished = true
				done:Fire()
			end
		end

		for player in sessions do
			pending += 1
			task.spawn(function()
				release(player)
				pending -= 1
				if pending == 0 then
					finish()
				end
			end)
		end
		if pending == 0 then
			return
		end
		task.delay(25, finish) -- BindToClose gives up at 30 s
		done.Event:Wait()
	end)
end

return table.freeze({
	start = start,
	get = get,
	processReceipt = processReceipt,
	loaded = loadedEvent.Event,
})
```

## Wiring a developer product

```lua
--!strict
-- ServerScriptService/Server/Shop.server.luau
local MarketplaceService = game:GetService("MarketplaceService")
local PlayerData = require(script.Parent.PlayerData)

MarketplaceService.ProcessReceipt = function(info)
	return PlayerData.processReceipt(info, function(_player, data, productId)
		-- The product catalog lives server-side; the client never names a price or reward.
		if productId == 1234567 then
			data.coins += 500
			return true
		end
		return false
	end)
end
```

Replace the placeholder ProductId with the real one from the developer dashboard. Never accept a product id or amount from a remote.

## Notes and trade-offs

- **Autosave cancel race:** `release` cancels the autosave thread; a request already sent may still land. `write` serializes through `session.saving` so the final write always runs after it.
- **Receipt growth:** `receipts` grows with purchases. Prune very old ids on schema migrations only if you accept that Roblox may, in rare cases, resend an old unprocessed receipt.
- **Lock expiry:** 300 s must comfortably exceed the longest gap between lock refreshes (autosave every 120-150 s plus retry time). Each autosave refreshes the lock time, so a live server never looks stale; a crashed server's lock expires after five minutes, which is the worst-case wait for that player.
- **Corrupt data on load:** the module kicks and unlocks without writing. Do not auto-repair what you cannot explain.
- **Studio:** `game.JobId` is empty in Studio and sessions from two Studio windows look like the same server. Test locking with live servers.
- **Not run here:** this module was written and traced, not run against a live DataStore.

## Migrations

Add a function at `migrations[n]` that upgrades `n` to `n + 1`; `latestVersion()` follows automatically. Migrations mutate in place, are idempotent on partial data, and never delete unknown fields. Data from a newer version than the server knows is refused, never downgraded, which protects rollouts where old and new servers overlap.

## Budgets

Requests are throttled per key and per server. Do not loop writes, do not save on every change, stagger autosaves, and keep each record small (the hard limit is about 4 MB; stay far below). For large or growing data, split into several keys or compress with `buffer`/serialization. For global lists use OrderedDataStore or MemoryStore, each wrapped like above.

## ProfileStore

When the user allows dependencies, prefer ProfileStore (successor to ProfileService): it implements session locking, reconcile, release, and shutdown handling with community testing. Search its current docs for the API before writing code. Keep all rules above: loaded checks, kick on failure, receipts idempotent.
