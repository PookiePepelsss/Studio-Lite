--!strict
local Matchmaker = require("./Matchmaker")
local MatchQueue = require("./MatchQueue")
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local rules: Matchmaker.Rules = { teams = 2, teamSize = 2, startGap = 100, gapPerSecond = 10, maxGap = 1000 }

local function party(id: string, size: number, rating: number, joinedAt: number?): Matchmaker.Entry
	return { id = id, members = table.create(size, 1), rating = rating, joinedAt = joinedAt or 0 }
end

local function ids(match: Matchmaker.Match): { string }
	local found: { string } = {}
	for _, team in match.teams do
		for _, entry in team do
			found[#found + 1] = entry.id
		end
	end
	table.sort(found)
	return found
end

describe("Matchmaker", function()
	it("fills both teams and leaves the rest queued", function()
		local matches = Matchmaker.form({ party("a", 1, 1000), party("b", 1, 1010), party("c", 1, 1020), party("d", 1, 1030), party("e", 1, 1040) }, 0, rules)
		expect(#matches).toBe(1)
		expect(#ids(matches[1])).toBe(4)
	end)

	it("never splits a party", function()
		local matches = Matchmaker.form({ party("solo", 1, 1000), party("duo1", 2, 1000), party("duo2", 2, 1000), party("solo2", 1, 1000) }, 0, rules)
		expect(#matches >= 1).toBe(true)
		for _, team in matches[1].teams do
			local size = 0
			for _, entry in team do
				size += #entry.members
			end
			expect(size).toBe(2)
		end
	end)

	it("looks past a party that does not fit", function()
		-- Nearest first would take the duo and strand a seat.
		local trio: Matchmaker.Rules = { teams = 1, teamSize = 4, startGap = 100, gapPerSecond = 0, maxGap = 100 }
		local matches = Matchmaker.form({ party("one", 1, 1000, 0), party("two", 2, 1001, 1), party("three", 3, 1002, 1) }, 5, trio)
		expect(ids(matches[1])).toEqual({ "one", "three" })
	end)

	it("widens the rating gap with waiting time, up to the limit", function()
		local entries = { party("a", 2, 1000), party("b", 2, 1300) }
		expect(#Matchmaker.form(entries, 0, rules)).toBe(0)
		expect(#Matchmaker.form(entries, 20, rules)).toBe(1)
		expect(#Matchmaker.form({ party("a", 2, 0), party("b", 2, 5000) }, 1e6, rules)).toBe(0)
	end)

	it("serves the longest wait first", function()
		local matches = Matchmaker.form({ party("new1", 2, 1000, 50), party("old", 2, 1000, 1), party("new2", 2, 1000, 40) }, 60, rules)
		expect(ids(matches[1])).toContain("old")
	end)

	it("ignores parties too big for a team", function()
		expect(#Matchmaker.form({ party("huge", 3, 1000), party("a", 2, 1000) }, 0, rules)).toBe(0)
	end)

	it("puts each party in at most one match, for a big mixed queue", function()
		math.randomseed(7)
		local entries: { Matchmaker.Entry } = {}
		for index = 1, 2000 do
			entries[index] = party(`p{index}`, math.random(1, 2), math.random(0, 3000), math.random(0, 60))
		end
		local started = os.clock()
		local matches = Matchmaker.form(entries, 60, rules)
		local seconds = os.clock() - started
		local seen: { [string]: boolean } = {}
		for _, match in matches do
			for _, id in ids(match) do
				expect(seen[id]).toBeNil()
				seen[id] = true
			end
		end
		expect(#matches > 700).toBe(true)
		expect(seconds < 0.5).toBe(true)
	end)
end)

describe("MatchQueue", function()
	local results: { [string]: MatchQueue.Assignment } = {}
	local queueCount = 0

	-- Two queue objects with the same name behave like two servers: they share only MemoryStore.
	local function servers(): (MatchQueue.MatchQueue, MatchQueue.MatchQueue)
		queueCount += 1
		table.clear(results)
		local config: MatchQueue.Config = {
			name = `Test{queueCount}`,
			rules = rules,
			passSeconds = 3,
			onMatched = function(partyId: string, assignment: MatchQueue.Assignment)
				assert(results[partyId] == nil, "matched twice")
				results[partyId] = assignment
			end,
		}
		return MatchQueue.new(config), MatchQueue.new(config)
	end

	it("matches parties from different servers into one reserved server", function()
		local first, second = servers()
		expect(first.join("a", { 1, 2 }, 1000)).toBe(true)
		expect(second.join("b", { 3, 4 }, 1010)).toBe(true)
		MockRoblox.advance(15)
		expect(results.a.reservedServerId).toBe(results.b.reservedServerId)
		expect(results.a.team).never.toBe(results.b.team)
		first.stop()
		second.stop()
	end)

	it("tells the match server who plays on which team", function()
		local first, second = servers()
		first.join("a", { 1, 2 }, 1000)
		second.join("b", { 3, 4 }, 1010)
		MockRoblox.advance(15)
		local place = MockRoblox.game :: any
		expect(MatchQueue.roster(`Test{queueCount}`)).toBeNil() -- a public server
		place.PrivateServerId = results.a.reservedServerId
		local roster = MatchQueue.roster(`Test{queueCount}`) :: MatchQueue.Roster
		expect(roster.teams[results.a.team]).toEqual({ 1, 2 })
		expect(roster.teams[results.b.team]).toEqual({ 3, 4 })
		place.PrivateServerId = ""
		first.stop()
		second.stop()
	end)

	it("does not match a party that left the queue", function()
		local first, second = servers()
		first.join("a", { 1, 2 }, 1000)
		first.leave("a")
		second.join("b", { 3, 4 }, 1000)
		MockRoblox.advance(20)
		expect(results).toEqual({})
		first.stop()
		second.stop()
	end)

	it("keeps a waiting party queued past the entry lifetime", function()
		local first, second = servers()
		first.join("a", { 1, 2 }, 1000)
		MockRoblox.advance(300)
		second.join("b", { 3, 4 }, 1000)
		MockRoblox.advance(15)
		expect(results.a).toBeTruthy()
		first.stop()
		second.stop()
	end)

	it("lets the same party queue again after a match", function()
		local first, second = servers()
		for _ = 1, 3 do
			table.clear(results)
			expect(first.join("a", { 1, 2 }, 1000)).toBe(true)
			expect(second.join("b", { 3, 4 }, 1000)).toBe(true)
			MockRoblox.advance(20)
			expect(results.a).toBeTruthy()
			expect(results.b).toBeTruthy()
		end
		first.stop()
		second.stop()
	end)

	it("survives MemoryStore failures", function()
		local first, second = servers()
		first.join("a", { 1, 2 }, 1000)
		second.join("b", { 3, 4 }, 1000)
		MockRoblox.failMemoryStore(6)
		MockRoblox.advance(60)
		expect(results.a).toBeTruthy()
		expect(results.b).toBeTruthy()
		first.stop()
		second.stop()
	end)

	it("stops completely", function()
		MockRoblox.advance(10)
		expect(MockRoblox.waitingThreads()).toBe(0)
		expect(MockRoblox.errors).toEqual({})
	end)
end)

if TestKit.run().failed > 0 then
	error("Matchmaking tests failed")
end
