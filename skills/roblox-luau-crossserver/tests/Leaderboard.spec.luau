--!strict
local Leaderboard = require("./Leaderboard")
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local function board(name: string, keep: any): (Leaderboard.Leaderboard, any)
	local created = Leaderboard.new({ name = name, size = 3, refreshSeconds = 60, keep = keep })
	return created, (MockRoblox.services.DataStoreService :: any):GetOrderedDataStore(name)
end

local function scores(rows: { Leaderboard.Row }): { number }
	local list: { number } = {}
	for index, row in rows do
		list[index] = row.score
	end
	return list
end

describe("Leaderboard", function()
	it("ranks the top scores and cuts the rest", function()
		local wins = board("Wins", "highest")
		for userId, score in { 5, 40, 10, 30 } do
			wins.submit(userId, score)
		end
		MockRoblox.advance(70)
		expect(scores(wins.top())).toEqual({ 40, 30, 10 })
		expect(wins.top()[1].userId).toBe(2)
		wins.stop()
	end)

	it("keeps the best score, or the latest, as asked", function()
		local best, bestStore = board("Best", "highest")
		local coins, coinStore = board("Coins", "latest")
		for _, score in { 50, 20 } do
			best.submit(1, score)
			coins.submit(1, score)
			best.flush(1)
			coins.flush(1)
		end
		expect(bestStore.data["1"]).toBe(50)
		expect(coinStore.data["1"]).toBe(20)
		best.stop()
		coins.stop()
	end)

	it("writes many changes once", function()
		local wins, store = board("Batch", "latest")
		local before = #store.calls
		for score = 1, 100 do
			wins.submit(1, score)
		end
		wins.flush(1)
		expect(#store.calls).toBe(before + 1)
		wins.stop()
	end)

	it("retries a failed write and keeps showing the old list", function()
		local wins, store = board("Fail", "highest")
		wins.submit(1, 7)
		store:failNext(1)
		wins.flush(1)
		expect(store.data["1"]).toBeNil()
		MockRoblox.advance(140)
		expect(scores(wins.top())).toEqual({ 7 })
		wins.stop()
	end)

	it("ignores scores that cannot be stored and rounds fractions down", function()
		local wins, store = board("Bad", "latest")
		wins.submit(1, 0 / 0)
		wins.submit(2, math.huge)
		wins.submit(3, 9.9)
		wins.stop()
		expect(store.data).toEqual({ ["3"] = 9 })
	end)
end)

if TestKit.run().failed > 0 then
	error("Leaderboard tests failed")
end
