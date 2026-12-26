--!strict
-- Moving from an older save system through PlayerData.start({ importLegacy }).
local MockDataStore = require("./MockDataStore")
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")
local PlayerData = require("./PlayerData")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local old = MockDataStore.new({ latencySeconds = 0.2, wait = MockRoblox.task.wait }) :: any
local store = (MockRoblox.services.DataStoreService :: any):GetDataStore("PlayerData_v1")
old.data["1"] = { Gold = 75, Items = { Wood = 3 } }
old.data["2"] = { Gold = 10 }
old.data["4"] = { Gold = 5 }

PlayerData.start({
	importLegacy = function(userId: number): { [string]: any }?
		local saved = old:GetAsync(tostring(userId))
		return if saved then { schemaVersion = 1, gold = saved.Gold, inventory = saved.Items } else nil
	end,
})

local function join(userId: number): (any, any)
	local player = MockRoblox.addPlayer(userId)
	MockRoblox.advance(2)
	return player, PlayerData.get(player)
end

describe("importLegacy", function()
	it("brings the old save in, upgraded, once", function()
		local player, data = join(1)
		expect(data.coins).toBe(75)
		expect(data.inventory).toEqual({ Wood = 3 })
		data.coins = 20
		MockRoblox.removePlayer(player)
		MockRoblox.advance(3)
		local _, again = join(1)
		expect(again.coins).toBe(20) -- the new record, not the old 75
	end)

	it("never gives an empty save when the old store fails", function()
		old:failNext(1)
		local player = join(2)
		expect(#player.kicks).toBe(1)
		MockRoblox.advance(3)
		local _, data = join(2)
		expect(data.coins).toBe(10)
	end)

	it("starts new players fresh", function()
		local _, data = join(3)
		expect(data.coins).toBe(0)
	end)

	it("frees the lock when the player leaves during the import", function()
		local player = MockRoblox.addPlayer(4)
		MockRoblox.advance(0.1)
		MockRoblox.removePlayer(player)
		MockRoblox.advance(3)
		expect(store.data.Player_4.lock).toBeNil()
		local _, data = join(4)
		expect(data.coins).toBe(5)
	end)

	it("keeps the newest receipts and drops very old ones", function()
		local receipts: { [string]: number } = {}
		for index = 1, 500 do
			receipts[`r{index}`] = index
		end
		store.data.Player_5 = { data = { schemaVersion = 2, coins = 1, inventory = {}, receipts = receipts } }
		local _, data = join(5)
		expect(data.receipts.r500).toBe(500)
		expect(data.receipts.r301).toBe(301)
		expect(data.receipts.r300).toBeNil()
	end)
end)

if TestKit.run().failed > 0 then
	error("LegacyImport tests failed")
end
