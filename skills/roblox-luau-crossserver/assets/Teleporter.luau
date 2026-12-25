--!strict
-- Teleports with retries for transient failures. Reserved servers by ReservedServerId (GUID).
-- Server-only. Players' data is saved and its session lock released by the PlayerData
-- module on PlayerRemoving; the destination waits for that lock before loading.

local HttpService = game:GetService("HttpService")
local TeleportService = game:GetService("TeleportService")

export type Request = {
	placeId: number,
	players: { Player },
	options: TeleportOptions?,
	attempts: number,
}

export type FailureHandler = (player: Player, reason: string) -> ()

local retryable: { [Enum.TeleportResult]: boolean } = {
	[Enum.TeleportResult.Flooded] = true,
	[Enum.TeleportResult.Failure] = true,
}

local pending: { [Player]: Request } = {}
local onGiveUp: FailureHandler? = nil

local function send(request: Request): boolean
	request.attempts += 1
	local ok, err = pcall(TeleportService.TeleportAsync, TeleportService, request.placeId, request.players, request.options)
	if not ok then
		warn(`[Teleporter] TeleportAsync failed (attempt {request.attempts}): {err}`)
	end
	return ok
end

-- The call itself failed, so nobody left: retry everyone together, or a party ends up spread
-- over different servers.
local function retryGroup(request: Request)
	const maxAttempts = 4
	if request.attempts >= maxAttempts then
		local handler = onGiveUp
		for _, player in request.players do
			if pending[player] == request then
				pending[player] = nil
				if handler then
					handler(player, "teleport call failed")
				end
			end
		end
		return
	end
	task.delay(math.min(2 ^ request.attempts, 15) + math.random(), function()
		local present: { Player } = {}
		for _, player in request.players do
			if player.Parent ~= nil and pending[player] == request then
				present[#present + 1] = player
			end
		end
		if #present == 0 then
			return
		end
		request.players = present
		if not send(request) then
			retryGroup(request)
		end
	end)
end

-- One player's teleport failed after the call was accepted (TeleportInitFailed).
local function retryLater(request: Request, player: Player, reason: string)
	const maxAttempts = 4
	if request.attempts >= maxAttempts then
		pending[player] = nil
		local handler = onGiveUp
		if handler then
			handler(player, reason)
		end
		return
	end
	task.delay(math.min(2 ^ request.attempts, 15) + math.random(), function()
		if player.Parent == nil or pending[player] ~= request then
			return -- left, arrived elsewhere, or started a newer teleport
		end
		local single: Request = { placeId = request.placeId, players = { player }, options = request.options, attempts = request.attempts }
		pending[player] = single
		if not send(single) then
			retryLater(single, player, "teleport call failed")
		end
	end)
end

local Teleporter = {}

-- Call once per server. `giveUp` runs when a player cannot be teleported after retries:
-- return them to a safe state (lobby, refund an entry fee) and tell them.
function Teleporter.start(giveUp: FailureHandler)
	onGiveUp = giveUp
	TeleportService.TeleportInitFailed:Connect(function(player: Player, result: Enum.TeleportResult, message: string)
		local request = pending[player]
		if not request or result == Enum.TeleportResult.IsTeleporting then
			return -- IsTeleporting: an earlier teleport is still running and may well succeed
		end
		if retryable[result] then
			retryLater(request, player, message)
		else
			pending[player] = nil
			if onGiveUp then
				onGiveUp(player, `{result.Name}: {message}`)
			end
		end
	end)
	game:GetService("Players").PlayerRemoving:Connect(function(player: Player)
		pending[player] = nil
	end)
end

-- A new id for a reserved server. Store it if later teleports must reach the same server.
function Teleporter.newReservedServerId(): string
	return HttpService:GenerateGUID(false)
end

-- Teleports a group (a party or a match) in one call so they land together; at most 50 players.
-- False means the first call failed and is being retried: wait for `giveUp` before refunding.
function Teleporter.teleport(placeId: number, players: { Player }, reservedServerId: string?): boolean
	if #players == 0 then
		return false
	end
	local options: TeleportOptions? = nil
	if reservedServerId then
		local reserved = Instance.new("TeleportOptions")
		reserved.ReservedServerId = reservedServerId
		options = reserved
	end
	local request: Request = { placeId = placeId, players = players, options = options, attempts = 0 }
	for _, player in players do
		pending[player] = request
	end
	if send(request) then
		return true
	end
	retryGroup(request)
	return false
end

return table.freeze(Teleporter)
