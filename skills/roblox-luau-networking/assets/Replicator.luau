--!strict
-- Batched delta replication. The server keeps the current state, sends each player one snapshot
-- when their client is ready, then one payload of changed keys per tick.
-- Server: local state = Replicator.server("StateDelta", "StateReady")
-- Client: local view = Replicator.client("StateDelta", "StateReady")

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Net = require(script.Parent.Net)

type Values = { [string]: any }
-- `removed` lists deleted keys: a nil value simply disappears from a table on the wire.
type Payload = { full: boolean?, set: Values?, removed: { string }? }
type Pending = { set: Values, removed: { [string]: true? } }

export type Server = {
	-- One player's own state. It wins over a shared value with the same key; nil removes it, which
	-- brings the shared value back.
	set: (player: Player, key: string, value: any) -> (),
	setAll: (key: string, value: any) -> (), -- shared state, also sent to players who join later
	stop: () -> (),
}

export type Client = {
	get: (key: string) -> any,
	observe: (key: string, handler: (value: any) -> ()) -> () -> (), -- runs now and on change
	stop: () -> (),
}

local Replicator = {}

-- Declare both remotes in Net.serve: `deltaName` server-to-client only (burst 0), `readyName`
-- client-to-server with Schema.args(), burst 2, perSecond 0.2. Never put another player's private
-- values in setAll.
function Replicator.server(deltaName: string, readyName: string): Server
	local shared: Values = {}
	local own: { [Player]: Values } = {}
	local ready: { [Player]: boolean } = {}
	local pending: { [Player]: Pending } = {}

	local function mark(player: Player, key: string, value: any)
		if not ready[player] then
			return -- the snapshot will carry it
		end
		local changes = pending[player]
		if not changes then
			changes = { set = {}, removed = {} }
			pending[player] = changes
		end
		changes.set[key] = value
		if value == nil then
			changes.removed[key] = true
		else
			changes.removed[key] = nil
		end
	end

	-- Tables are always sent: they may have been changed in place.
	local function isUnchanged(old: any, new: any): boolean
		return old == new and type(new) ~= "table"
	end

	local function set(player: Player, key: string, value: any)
		local values = own[player]
		if not values then
			if player.Parent ~= Players then
				return
			end
			values = {}
			own[player] = values
		end
		if isUnchanged(values[key], value) then
			return
		end
		values[key] = value
		mark(player, key, if value == nil then shared[key] else value)
	end

	local function setAll(key: string, value: any)
		if isUnchanged(shared[key], value) then
			return
		end
		shared[key] = value
		for player in ready do
			local values = own[player]
			if not values or values[key] == nil then
				mark(player, key, value)
			end
		end
	end

	Net.on(readyName, function(player: Player)
		local values = table.clone(shared)
		for key, value in own[player] or {} do
			values[key] = value
		end
		ready[player] = true
		pending[player] = nil -- included in the snapshot
		local snapshot: Payload = { full = true, set = values }
		Net.fireClient(deltaName, player, snapshot)
	end)

	-- One payload per player per tick, and nothing at all on ticks without changes.
	local function flush()
		local batch = pending
		pending = {}
		for player, changes in batch do
			local removed: { string } = {}
			for key in changes.removed do
				removed[#removed + 1] = key
			end
			local payload: Payload = { set = changes.set, removed = if #removed > 0 then removed else nil }
			Net.fireClient(deltaName, player, payload)
		end
	end

	local heartbeat = RunService.Heartbeat:Connect(function()
		if next(pending) ~= nil then
			flush()
		end
	end)
	local leaving = Players.PlayerRemoving:Connect(function(player: Player)
		own[player] = nil
		ready[player] = nil
		pending[player] = nil
	end)

	return {
		set = set,
		setAll = setAll,
		stop = function()
			heartbeat:Disconnect()
			leaving:Disconnect()
		end,
	}
end

function Replicator.client(deltaName: string, readyName: string): Client
	local values: Values = {}
	local observers: { [string]: { [(any) -> ()]: true? } } = {}

	local function notify(key: string)
		local handlers = observers[key]
		if not handlers then
			return
		end
		-- A clone: handlers may subscribe or unsubscribe while this runs.
		for handler in table.clone(handlers) do
			if handlers[handler] then
				task.spawn(handler, values[key])
			end
		end
	end

	local delta = Net.remote(deltaName) :: RemoteEvent
	local connection = delta.OnClientEvent:Connect(function(payload: Payload)
		local changed: { [string]: boolean } = {}
		if payload.full then
			for key in values do
				changed[key] = true
			end
			values = {}
		end
		for key, value in payload.set or {} do
			values[key] = value
			changed[key] = true
		end
		for _, key in payload.removed or {} do
			values[key] = nil
			changed[key] = true
		end
		for key in changed do
			notify(key)
		end
	end);
	-- Ask only after listening, so the snapshot cannot arrive before the handler exists.
	(Net.remote(readyName) :: RemoteEvent):FireServer()

	return {
		get = function(key: string): any
			return values[key]
		end,
		observe = function(key: string, handler: (value: any) -> ()): () -> ()
			local list = observers[key]
			if not list then
				list = {}
				observers[key] = list
			end
			list[handler] = true
			if values[key] ~= nil then
				task.spawn(handler, values[key])
			end
			return function()
				list[handler] = nil
			end
		end,
		stop = function()
			connection:Disconnect()
			table.clear(observers)
		end,
	}
end

return table.freeze(Replicator)
