--!strict
-- Suspicion score per player. Points fade with time, so a laggy player who trips a check now and
-- then never reaches the limit, while a cheat that trips it every second does. Kicks; never bans.

local Players = game:GetService("Players")

type Score = { points: number, last: number }

local scores: { [Player]: Score } = {}

Players.PlayerRemoving:Connect(function(player: Player)
	scores[player] = nil
end)

-- Weights: 1 for things lag can cause, 5 for things no normal client can send.
local function flag(player: Player, reason: string, weight: number?): number
	const kickAt = 20
	const fadePerMinute = 6
	if player.Parent ~= Players then
		return 0
	end
	local now = os.clock()
	local score = scores[player]
	if not score then
		score = { points = 0, last = now }
		scores[player] = score
	end
	local before = math.max(0, score.points - (now - score.last) * fadePerMinute / 60)
	score.points = before + (weight or 1)
	score.last = now
	if before // 5 ~= score.points // 5 then
		-- Every fifth point only: a spammer must not be able to flood the log. No payloads.
		warn(`[Violations] {player.UserId} {reason} ({math.floor(score.points)}/{kickAt})`)
	end
	if score.points >= kickAt then
		player:Kick("Disconnected due to unexpected activity.")
	end
	return score.points
end

return table.freeze({ flag = flag })
