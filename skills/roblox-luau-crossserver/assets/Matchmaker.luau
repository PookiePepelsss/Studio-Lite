--!strict
-- Turns a list of waiting parties into full matches. Pure: no services, no yields.
-- Parties are never split between teams, ratings are close, and the allowed gap widens the
-- longer a party waits, so nobody waits forever for a perfect match.

export type Entry = {
	id: string, -- party id, or the user id for a solo player
	members: { number }, -- user ids
	rating: number, -- party average
	joinedAt: number, -- os.time() when they queued
}

export type Rules = {
	teams: number,
	teamSize: number,
	startGap: number, -- largest rating difference accepted at once
	gapPerSecond: number, -- how fast that grows while waiting
	maxGap: number,
}

export type Match = { teams: { { Entry } } }

-- Places entries so that every team ends exactly full; nil when no combination does.
-- `candidates` come nearest rating first, and the first one is always included.
local function fill(candidates: { Entry }, rules: Rules): { { Entry } }?
	const searchLimit = 3000 -- stops awkward party sizes from costing a frame
	local teams: { { Entry } } = {}
	local space: { number } = {}
	local ratings: { number } = {}
	for index = 1, rules.teams do
		teams[index], space[index], ratings[index] = {}, rules.teamSize, 0
	end
	local open = rules.teams * rules.teamSize
	local steps = 0

	local function place(index: number): boolean
		if open == 0 then
			return true
		end
		steps += 1
		local entry = candidates[index]
		if not entry or steps > searchLimit then
			return false
		end
		local size = #entry.members
		-- Weakest team first, which keeps the teams even.
		local order: { number } = {}
		for team = 1, rules.teams do
			if space[team] >= size then
				order[#order + 1] = team
			end
		end
		table.sort(order, function(a: number, b: number): boolean
			return if ratings[a] ~= ratings[b] then ratings[a] < ratings[b] else a < b
		end)
		local tried: { [number]: boolean } = {}
		for _, team in order do
			if tried[space[team]] then
				continue -- a team with the same space left leads to the same result
			end
			tried[space[team]] = true
			table.insert(teams[team], entry)
			space[team] -= size
			ratings[team] += entry.rating * size
			open -= size
			if place(index + 1) then
				return true
			end
			table.remove(teams[team])
			space[team] += size
			ratings[team] -= entry.rating * size
			open += size
		end
		return index > 1 and place(index + 1) -- skip this party, but never the one being matched
	end

	return if place(1) then teams else nil
end

-- Longest wait first. Each entry lands in at most one match; the rest stay queued.
local function form(entries: { Entry }, now: number, rules: Rules): { Match }
	const nearestConsidered = 32
	local byRating: { Entry } = {}
	for _, entry in entries do
		if #entry.members >= 1 and #entry.members <= rules.teamSize then
			byRating[#byRating + 1] = entry
		end
	end
	table.sort(byRating, function(a: Entry, b: Entry): boolean
		return if a.rating ~= b.rating then a.rating < b.rating else a.id < b.id
	end)
	-- Links to the nearest entry still waiting on each side, so matched ones cost nothing to skip.
	local count = #byRating
	local lower: { number } = table.create(count, 0)
	local higher: { number } = table.create(count, 0)
	local order: { number } = table.create(count, 0)
	for index = 1, count do
		lower[index], higher[index], order[index] = index - 1, index + 1, index
	end
	table.sort(order, function(a: number, b: number): boolean
		local first, second = byRating[a], byRating[b]
		return if first.joinedAt ~= second.joinedAt then first.joinedAt < second.joinedAt else a < b
	end)

	local positions: { [Entry]: number } = {}
	for index, entry in byRating do
		positions[entry] = index
	end
	local matched: { [number]: boolean } = {}
	local matches: { Match } = {}
	for _, seedIndex in order do
		if matched[seedIndex] then
			continue
		end
		local seed = byRating[seedIndex]
		local gap = math.min(rules.maxGap, rules.startGap + rules.gapPerSecond * math.max(0, now - seed.joinedAt))
		local candidates: { Entry } = { seed }
		local below, above = lower[seedIndex], higher[seedIndex]
		while #candidates < nearestConsidered do
			local down = if below >= 1 then seed.rating - byRating[below].rating else math.huge
			local up = if above <= count then byRating[above].rating - seed.rating else math.huge
			if math.min(down, up) > gap then
				break
			end
			if down <= up then
				candidates[#candidates + 1] = byRating[below]
				below = lower[below]
			else
				candidates[#candidates + 1] = byRating[above]
				above = higher[above]
			end
		end
		local teams = fill(candidates, rules)
		if not teams then
			continue
		end
		matches[#matches + 1] = { teams = teams }
		for _, team in teams do
			for _, entry in team do
				local index = positions[entry]
				matched[index] = true
				if lower[index] >= 1 then
					higher[lower[index]] = higher[index]
				end
				if higher[index] <= count then
					lower[higher[index]] = lower[index]
				end
			end
		end
	end
	return matches
end

return table.freeze({ form = form })
