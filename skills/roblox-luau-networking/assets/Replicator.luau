--!strict
-- Batched delta replication: mark changes as they happen, send one payload per player per tick.
-- Only changed keys are sent; later writes in the same tick overwrite earlier ones.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Net = require(script.Parent.Net)

export type Replicator = {
	set: (player: Player, key: string, value: any) -> (),
	setAll: (key: string, value: any) -> (),
	stop: () -> (),
}

-- `remoteName` must be a reliable remote declared in Net.serve with a client-only purpose.
local function create(remoteName: string): Replicator
	local pending: { [Player]: { [string]: any } } = {}
	local anyPending = false

	local function set(player: Player, key: string, value: any)
		local changes = pending[player]
		if not changes then
			changes = {}
			pending[player] = changes
		end
		changes[key] = value
		anyPending = true
	end

	local function setAll(key: string, value: any)
		for _, player in Players:GetPlayers() do
			set(player, key, value)
		end
	end

	-- A fresh table per player per flush, only when something changed (not per change, not per frame when idle).
	local function flush()
		local batch = pending
		pending = {}
		anyPending = false
		for player, changes in batch do
			if player.Parent == Players then
				Net.fireClient(remoteName, player, changes)
			end
		end
	end

	local connection = RunService.Heartbeat:Connect(function()
		if anyPending then
			flush()
		end
	end)
	local leaving = Players.PlayerRemoving:Connect(function(player: Player)
		pending[player] = nil
	end)

	return {
		set = set,
		setAll = setAll,
		stop = function()
			connection:Disconnect()
			leaving:Disconnect()
		end,
	}
end

return table.freeze({ new = create })
