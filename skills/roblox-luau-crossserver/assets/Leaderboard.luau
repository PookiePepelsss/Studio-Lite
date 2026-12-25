--!strict
-- Global leaderboard on an OrderedDataStore: few writes, one cached read per server, and safe
-- failure (the old list stays up). Server-only. It is a copy for display: the real score lives in
-- the player's own data, so a lost write only makes the board late.

local DataStoreService = game:GetService("DataStoreService")

export type Row = { rank: number, userId: number, score: number }

export type Config = {
	name: string, -- put the season or week in it ("Wins_2026_W52") and the board resets by itself
	size: number, -- rows shown, 1 to 100
	refreshSeconds: number, -- 60 or more
	keep: "highest" | "latest", -- best score ever, or current amount
}

export type Leaderboard = {
	submit: (userId: number, score: number) -> (), -- cheap; written at the next refresh
	flush: (userId: number) -> (), -- write now: call on PlayerRemoving. Yields.
	top: () -> { Row }, -- never yields; empty until the first refresh
	stop: () -> (), -- writes what is left. Yields: call from BindToClose.
}

local function new(config: Config, onRefresh: ((rows: { Row }) -> ())?): Leaderboard
	assert(config.size >= 1 and config.size <= 100, "Leaderboard: size must be 1 to 100")
	local store = DataStoreService:GetOrderedDataStore(config.name)
	local pending: { [number]: number } = {}
	local rows: { Row } = {}
	local running = true

	local function flush(userId: number)
		local score = pending[userId]
		if score == nil then
			return
		end
		pending[userId] = nil
		local ok, err = pcall(function()
			store:UpdateAsync(tostring(userId), function(old: any): any
				if old == score or (config.keep == "highest" and old ~= nil and old > score) then
					return nil -- nothing to change: skips the write
				end
				return score, { userId }
			end)
		end)
		if not ok then
			warn(`[Leaderboard] {config.name} write failed: {err}`)
			if pending[userId] == nil then
				pending[userId] = score -- unless a newer score arrived meanwhile
			end
		end
	end

	local function flushAll()
		for userId in table.clone(pending) do
			flush(userId)
		end
	end

	local function refresh()
		local ok, result = pcall(function(): { any }
			return store:GetSortedAsync(false, config.size):GetCurrentPage() :: any
		end)
		if not ok then
			warn(`[Leaderboard] {config.name} read failed: {result}`)
			return
		end
		local fresh: { Row } = {}
		for rank, item in result do
			local row: Row = { rank = rank, userId = tonumber(item.key) or 0, score = item.value }
			fresh[rank] = row
		end
		rows = fresh
		if onRefresh then
			task.spawn(onRefresh, rows)
		end
	end

	task.spawn(function()
		while running do
			flushAll()
			refresh()
			task.wait(config.refreshSeconds + math.random() * 5) -- servers must not read in step
		end
	end)

	return {
		submit = function(userId: number, score: number)
			-- OrderedDataStore keeps whole numbers only. Times: submit milliseconds.
			if score ~= score or math.abs(score) >= 2 ^ 53 then
				return
			end
			local whole = math.floor(score)
			local waiting = pending[userId]
			pending[userId] = if config.keep == "highest" and waiting then math.max(waiting, whole) else whole
		end,
		flush = flush,
		top = function(): { Row }
			return rows
		end,
		stop = function()
			running = false
			flushAll()
		end,
	}
end

return table.freeze({ new = new })
