--!strict
-- PlayerData end to end on MockRoblox: join, autosave, leave, purchases, and shutdown.
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")
MockRoblox.setStoreOptions({ latencySeconds = 0.5 })
local PlayerData = require("./PlayerData")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local store = (MockRoblox.services.DataStoreService :: any):GetDataStore("PlayerData_v1")
local loadedPlayers: { any } = {}
PlayerData.loaded:Connect(function(player: any)
	loadedPlayers[#loadedPlayers + 1] = player
end)
PlayerData.start()
local nextId = 0

local function join(): (any, any, string)
	nextId += 1
	local player = MockRoblox.addPlayer(nextId)
	MockRoblox.advance(2)
	return player, PlayerData.get(player), `Player_{nextId}`
end

local function grantCoins(_player: any, data: any): boolean
	data.coins += 500
	return true
end

describe("PlayerData", function()
	TestKit.beforeEach(function()
		-- Other players' autosaves would use up scripted failures.
		for _, player in MockRoblox.services.Players:GetPlayers() do
			MockRoblox.removePlayer(player)
		end
		MockRoblox.advance(5)
	end)

	it("loads a new player and announces it", function()
		local player, data = join()
		expect(data.coins).toBe(0)
		expect(loadedPlayers[#loadedPlayers]).toBe(player)
	end)

	it("is nil until the load finishes", function()
		nextId += 1
		local player = MockRoblox.addPlayer(nextId)
		expect(PlayerData.get(player)).toBeNil()
		MockRoblox.advance(2)
		expect(PlayerData.get(player)).toBeTruthy()
	end)

	it("saves on leave, frees the lock, and loads the same data on rejoin", function()
		local player, data, key = join()
		data.coins = 42
		MockRoblox.removePlayer(player)
		MockRoblox.advance(3)
		expect(store.data[key].data.coins).toBe(42)
		expect(store.data[key].lock).toBeNil()
		local again = MockRoblox.addPlayer(player.UserId)
		MockRoblox.advance(2)
		expect((PlayerData.get(again) :: any).coins).toBe(42)
	end)

	it("makes an instant rejoin wait for the leaving save", function()
		local player, data = join()
		data.coins = 7
		MockRoblox.removePlayer(player)
		local again = MockRoblox.addPlayer(player.UserId)
		MockRoblox.advance(10)
		expect((PlayerData.get(again) :: any).coins).toBe(7)
	end)

	it("tags the record with the player's id, for deletion requests", function()
		local player, _, key = join()
		expect(store.userIds[key]).toEqual({ player.UserId })
	end)

	it("autosaves and keeps the lock fresh for a long session", function()
		local player, data, key = join()
		data.coins = 9
		MockRoblox.advance(700)
		expect(store.data[key].data.coins).toBe(9)
		expect(MockRoblox.os.time() - store.data[key].lock.time < 300).toBe(true)
		expect(#player.kicks).toBe(0)
	end)

	it("kicks when another server took over, and leaves its data alone", function()
		local player, data, key = join()
		data.coins = 999
		store.data[key] = { data = { schemaVersion = 2, coins = 5, inventory = {}, receipts = {} }, lock = { token = "other", time = MockRoblox.os.time() } }
		expect(MockRoblox.run(function()
			return PlayerData.saveNow(player)
		end)).toBe(false)
		MockRoblox.advance(5)
		expect(#player.kicks).toBe(1)
		expect(store.data[key].data.coins).toBe(5)
	end)

	it("frees the lock when the player leaves during the load", function()
		nextId += 1
		local player = MockRoblox.addPlayer(nextId)
		MockRoblox.advance(0.2)
		MockRoblox.removePlayer(player)
		MockRoblox.advance(5)
		expect(store.data[`Player_{nextId}`].lock).toBeNil()
	end)

	it("upgrades old records and fills in new fields", function()
		nextId += 1
		store.data[`Player_{nextId}`] = { data = { schemaVersion = 1, gold = 30 } }
		local player = MockRoblox.addPlayer(nextId)
		MockRoblox.advance(2)
		local data = PlayerData.get(player) :: any
		expect(data.coins).toBe(30)
		expect(data.receipts).toEqual({})
	end)

	it("refuses data from a newer version without touching it", function()
		nextId += 1
		store.data[`Player_{nextId}`] = { data = { schemaVersion = 99, coins = 1 } }
		local player = MockRoblox.addPlayer(nextId)
		MockRoblox.advance(3)
		expect(#player.kicks).toBe(1)
		expect(store.data[`Player_{nextId}`].data.schemaVersion).toBe(99)
		expect(store.data[`Player_{nextId}`].lock).toBeNil()
	end)

	it("grants a purchase once, even when the first save's answer is lost", function()
		local player, data, key = join()
		local info = { PurchaseId = "r1", PlayerId = player.UserId, ProductId = 1 }
		store:loseNextResponses(1)
		local first = MockRoblox.run(function()
			return PlayerData.processReceipt(info, grantCoins)
		end)
		local second = MockRoblox.run(function()
			return PlayerData.processReceipt(info, grantCoins)
		end)
		expect(first).toBe(MockRoblox.Enum.ProductPurchaseDecision.PurchaseGranted)
		expect(second).toBe(MockRoblox.Enum.ProductPurchaseDecision.PurchaseGranted)
		expect(data.coins).toBe(500)
		expect(store.data[key].data.coins).toBe(500)
	end)

	it("does not confirm a purchase that never reached the store", function()
		local player, data = join()
		local info = { PurchaseId = "r2", PlayerId = player.UserId, ProductId = 1 }
		store:failNext(5)
		expect(MockRoblox.run(function()
			return PlayerData.processReceipt(info, grantCoins)
		end)).toBe(MockRoblox.Enum.ProductPurchaseDecision.NotProcessedYet)
		expect(MockRoblox.run(function()
			return PlayerData.processReceipt(info, grantCoins)
		end)).toBe(MockRoblox.Enum.ProductPurchaseDecision.PurchaseGranted)
		expect(data.coins).toBe(500)
	end)

	it("saves everyone at shutdown, including a player who left a moment before", function()
		local early, earlyData, earlyKey = join()
		local _, lateData, lateKey = join()
		earlyData.coins, lateData.coins = 11, 22
		-- PlayerRemoving starts the save; the server then closes while it is still in flight.
		MockRoblox.removePlayer(early)
		local seconds = MockRoblox.shutdown()
		expect(store.data[earlyKey].data.coins).toBe(11)
		expect(store.data[lateKey].data.coins).toBe(22)
		expect(store.data[earlyKey].lock).toBeNil()
		expect(seconds < 30).toBe(true)
	end)

	it("runs without a script error", function()
		expect(MockRoblox.errors).toEqual({})
	end)
end)

if TestKit.run().failed > 0 then
	error("PlayerData tests failed")
end
