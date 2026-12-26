--!strict
-- Cross-server matchmaking queue on MemoryStore: every server queues its own parties, one server
-- at a time forms matches (MemoryLock), and every server collects the results for its own parties.
-- Nothing depends on a message arriving or on a server surviving: entries, locks, and assignments
-- all expire. Server-only. Matching rules live in Matchmaker.
--
-- MemoryStore cost per minute: 2 per waiting party to stay queued, 20 per waiting party to poll,
-- and for the matching server up to 1 per queued party per pass. Raise `passSeconds` for big queues.

local HttpService = game:GetService("HttpService")
local MemoryStoreService = game:GetService("MemoryStoreService")

local Matchmaker = require(script.Parent.Matchmaker)
local MemoryLock = require(script.Parent.MemoryLock)

export type Assignment = {
	reservedServerId: string, -- teleport the party here (Teleporter.teleport)
	team: number,
}

-- What the match server needs to seat everyone: user ids per team.
export type Roster = { teams: { { number } } }

export type Config = {
	name: string, -- one queue per mode, e.g. "Ranked2v2"
	rules: Matchmaker.Rules,
	passSeconds: number, -- how often to match and to look for results (3 is a good start)
	-- Runs once per party, on the server that queued it.
	onMatched: (partyId: string, assignment: Assignment) -> (),
}

export type MatchQueue = {
	join: (partyId: string, members: { number }, rating: number) -> boolean, -- false: call failed, not queued
	leave: (partyId: string) -> (), -- cancelled, or a member left the game
	stop: () -> (),
}

local function new(config: Config): MatchQueue
	const entrySeconds = 90
	const refreshSeconds = 30
	const assignmentSeconds = 120
	const rosterSeconds = 3600
	local queue = MemoryStoreService:GetSortedMap(`Queue_{config.name}`)
	local assignments = MemoryStoreService:GetHashMap(`Assigned_{config.name}`)
	local rosters = MemoryStoreService:GetHashMap(`Roster_{config.name}`)
	local waiting: { [string]: { entry: Matchmaker.Entry, refreshedAt: number } } = {}
	-- Party id -> joinedAt of the entry already matched here. A slow refresh can put that entry back;
	-- a later joinedAt means the party has queued again and may be matched.
	local justAssigned: { [string]: { joinedAt: number, at: number } } = {}
	local running = true

	local function attempt(label: string, operation: () -> ()): boolean
		local ok, err = pcall(operation)
		if not ok then
			warn(`[MatchQueue] {config.name} {label} failed: {err}`)
		end
		return ok
	end

	local function writeEntry(entry: Matchmaker.Entry): boolean
		return attempt("queue write", function()
			queue:SetAsync(entry.id, entry, entrySeconds, entry.joinedAt)
		end)
	end

	local function removeEntry(partyId: string)
		attempt("queue remove", function()
			queue:RemoveAsync(partyId)
		end)
	end

	-- An assignment, not a message, is the truth: poll for it, then keep the queue entry alive.
	local function collect(partyId: string)
		local mine = waiting[partyId]
		local found: Assignment? = nil
		local ok = attempt("assignment read", function()
			found = assignments:GetAsync(partyId) :: any
		end)
		if not ok or waiting[partyId] ~= mine then
			return -- try again next pass, or the party left while we asked
		end
		if found then
			waiting[partyId] = nil
			task.spawn(config.onMatched, partyId, found)
			attempt("assignment remove", function()
				assignments:RemoveAsync(partyId)
			end)
		elseif os.clock() - mine.refreshedAt >= refreshSeconds and writeEntry(mine.entry) then
			mine.refreshedAt = os.clock()
			if not waiting[partyId] then
				removeEntry(partyId) -- left during the write, which put them back
			end
		end
	end

	local function readQueue(): { Matchmaker.Entry }
		const pageSize = 200
		local entries: { Matchmaker.Entry } = {}
		local lower: any = nil
		while true do
			local page: { any } = queue:GetRangeAsync(Enum.SortDirection.Ascending, pageSize, lower) :: any
			for _, item in page do
				local handled = justAssigned[item.key]
				if not handled or item.value.joinedAt > handled.joinedAt then
					entries[#entries + 1] = item.value
				end
			end
			if #page < pageSize then
				return entries
			end
			lower = { key = page[#page].key, sortKey = page[#page].sortKey }
		end
	end

	local function matchPass(lock: MemoryLock.Lock)
		local now = os.time()
		for partyId, handled in justAssigned do
			if now - handled.at > entrySeconds then
				justAssigned[partyId] = nil
			end
		end
		for _, match in Matchmaker.form(readQueue(), now, config.rules) do
			-- Another server may have taken over during a slow call: two matchers would double-book.
			if not MemoryLock.renew(lock, 30) then
				return
			end
			local reservedServerId = HttpService:GenerateGUID(false)
			local roster: Roster = { teams = {} }
			for team, parties in match.teams do
				local members: { number } = {}
				for _, entry in parties do
					table.move(entry.members, 1, #entry.members, #members + 1, members)
				end
				roster.teams[team] = members
			end
			-- First, so no player can arrive at a match that does not know its teams.
			rosters:SetAsync(reservedServerId, roster, rosterSeconds)
			for team, parties in match.teams do
				for _, entry in parties do
					justAssigned[entry.id] = { joinedAt = entry.joinedAt, at = now }
					-- Assign before removing: a crash in between leaves an entry that expires, while the
					-- other order would lose the party.
					assignments:SetAsync(entry.id, { reservedServerId = reservedServerId, team = team }, assignmentSeconds)
					queue:RemoveAsync(entry.id)
				end
			end
		end
	end

	task.spawn(function()
		local lock: MemoryLock.Lock? = nil
		while running do
			for partyId in table.clone(waiting) do
				if waiting[partyId] then
					collect(partyId)
				end
			end
			if next(waiting) ~= nil then
				if not lock or not MemoryLock.renew(lock, 30) then
					lock = MemoryLock.acquire(`Matcher_{config.name}`, "lock", 30)
				end
				local held = lock
				if held then
					attempt("match pass", function()
						matchPass(held)
					end)
				end
			elseif lock then
				MemoryLock.release(lock) -- nobody waiting here: let a server with players do it
				lock = nil
			end
			task.wait(config.passSeconds + math.random() * 0.5)
		end
		if lock then
			MemoryLock.release(lock)
		end
	end)

	local function leave(partyId: string)
		if waiting[partyId] then
			waiting[partyId] = nil
			removeEntry(partyId)
		end
	end

	return {
		join = function(partyId: string, members: { number }, rating: number): boolean
			if waiting[partyId] or not running then
				return false
			end
			local entry: Matchmaker.Entry = { id = partyId, members = members, rating = rating, joinedAt = os.time() }
			local mine = { entry = entry, refreshedAt = os.clock() }
			waiting[partyId] = mine
			-- A result left over from an earlier queue would send them to a match that is over.
			local ok = attempt("assignment clear", function()
				assignments:RemoveAsync(partyId)
			end) and writeEntry(entry)
			if waiting[partyId] ~= mine then
				removeEntry(partyId) -- left while queueing
				return false
			end
			if not ok then
				waiting[partyId] = nil
			end
			return ok
		end,
		leave = leave,
		stop = function()
			running = false
			for partyId in table.clone(waiting) do
				leave(partyId)
			end
		end,
	}
end

-- For the match place: who plays, and on which team. Yields. Nil when this is not a match server,
-- the match is over an hour old, or MemoryStore is down: then form teams from who is here.
-- A reserved server's PrivateServerId is the id the queue chose (Studio Team Test may differ).
local function roster(queueName: string): Roster?
	const attempts = 3
	if game.PrivateServerId == "" or game.PrivateServerOwnerId ~= 0 then
		return nil
	end
	for attempt = 1, attempts do
		local ok, found = pcall(function(): any
			return MemoryStoreService:GetHashMap(`Roster_{queueName}`):GetAsync(game.PrivateServerId)
		end)
		if ok then
			return found
		end
		if attempt < attempts then
			task.wait(attempt)
		end
	end
	return nil
end

return table.freeze({ new = new, roster = roster })
