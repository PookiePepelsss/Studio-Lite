--!strict
-- Token bucket per player. One limiter per remote or action. Allocates once per player.
-- The networking registry (Net.luau) already does this for its remotes.

local Players = game:GetService("Players")

type Bucket = { tokens: number, last: number }

export type Options = {
	burst: number, -- calls allowed at once
	perSecond: number, -- sustained rate
}

export type RateLimiter = {
	-- Takes `cost` tokens (default 1). False means over the limit: drop the call.
	allow: (player: Player, cost: number?) -> boolean,
}

local function new(options: Options): RateLimiter
	local buckets: { [Player]: Bucket } = {}
	Players.PlayerRemoving:Connect(function(player: Player)
		buckets[player] = nil
	end)
	return {
		allow = function(player: Player, cost: number?): boolean
			local now = os.clock()
			local bucket = buckets[player]
			if not bucket then
				if player.Parent ~= Players then
					return false -- a late call from a player who left must not create a new entry
				end
				bucket = { tokens = options.burst, last = now }
				buckets[player] = bucket
			end
			bucket.tokens = math.min(options.burst, bucket.tokens + (now - bucket.last) * options.perSecond)
			bucket.last = now
			local price = cost or 1
			if bucket.tokens < price then
				return false
			end
			bucket.tokens -= price
			return true
		end,
	}
end

return table.freeze({ new = new })
