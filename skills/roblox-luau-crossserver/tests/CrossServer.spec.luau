--!strict
-- Locks, messages, and teleports on MockRoblox, including the failures that only happen live.
local MemoryLock = require("./MemoryLock")
local Messenger = require("./Messenger")
local MockRoblox = require("./MockRoblox")
local Teleporter = require("./Teleporter")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local TeleportService = MockRoblox.services.TeleportService :: any
local MessagingService = MockRoblox.services.MessagingService :: any
local Result = MockRoblox.Enum.TeleportResult
local gaveUp: { string } = {}
Teleporter.start(function(player: Player, _reason: string)
	gaveUp[#gaveUp + 1] = player.Name
end)

describe("MemoryLock", function()
	it("gives the lock to one holder", function()
		local first = MemoryLock.acquire("Locks", "job", 30)
		expect(first).toBeTruthy()
		expect(MemoryLock.acquire("Locks", "job", 30)).toBeNil()
		MemoryLock.release(first :: any)
		expect(MemoryLock.acquire("Locks", "job", 30)).toBeTruthy()
	end)

	it("expires when the holder dies, and tells the old holder to stop", function()
		local first = MemoryLock.acquire("Locks", "crash", 30) :: any
		MockRoblox.advance(31)
		local second = MemoryLock.acquire("Locks", "crash", 30) :: any
		expect(second).toBeTruthy()
		expect(MemoryLock.renew(first, 30)).toBe(false)
		MemoryLock.release(first) -- must not free the new holder's lock
		expect(MemoryLock.renew(second, 30)).toBe(true)
	end)

	it("stays held while renewed, and reports failures as not held", function()
		local lock = MemoryLock.acquire("Locks", "long", 30) :: any
		for _ = 1, 5 do
			MockRoblox.advance(20)
			expect(MemoryLock.renew(lock, 30)).toBe(true)
		end
		MockRoblox.failMemoryStore(1)
		expect(MemoryLock.renew(lock, 30)).toBe(false)
	end)
end)

describe("Messenger", function()
	it("delivers once and drops duplicates", function()
		local got: { any } = {}
		Messenger.subscribe("News", function(body: any)
			got[#got + 1] = body
		end)
		expect(Messenger.publish("News", { text = "hi" })).toBe(true)
		MessagingService:PublishAsync("News", { id = "same", sentAt = 0, body = 1 })
		MessagingService:PublishAsync("News", { id = "same", sentAt = 0, body = 1 })
		expect(got).toEqual({ { text = "hi" }, 1 })
	end)

	it("reads messages sent from outside the game, which arrive as text", function()
		local got: { any } = {}
		Messenger.subscribe("Admin", function(body: any)
			got[#got + 1] = body
		end)
		MessagingService:PublishAsync("Admin", '{"id":"cloud-1","sentAt":1,"body":{"event":"Boss"}}')
		MessagingService:PublishAsync("Admin", "not json")
		MessagingService:PublishAsync("Admin", "5")
		expect(got).toEqual({ { event = "Boss" } })
		expect(MockRoblox.errors).toEqual({})
	end)

	it("refuses messages over the size limit", function()
		expect(Messenger.publish("News", string.rep("x", 1100))).toBe(false)
	end)
end)

describe("Teleporter", function()
	local function group(...: number): { any }
		local players: { any } = {}
		for _, id in { ... } do
			players[#players + 1] = MockRoblox.addPlayer(id)
		end
		return players
	end

	it("retries a failed call with the whole group together", function()
		local players = group(1, 2)
		TeleportService.failNext = 1
		Teleporter.teleport(50, players, "room")
		MockRoblox.advance(10)
		local call = TeleportService.calls[#TeleportService.calls]
		expect(call.players).toEqual(players)
		expect(call.options.ReservedServerId).toBe("room")
	end)

	it("gives up after four tries, once per player", function()
		table.clear(gaveUp)
		TeleportService.failNext = 4
		Teleporter.teleport(50, group(3), nil)
		MockRoblox.advance(60)
		expect(gaveUp).toEqual({ "Player3" })
	end)

	it("does not refund a player whose teleport is already under way", function()
		table.clear(gaveUp)
		local player = group(4)[1]
		Teleporter.teleport(50, { player }, nil)
		TeleportService.TeleportInitFailed:Fire(player, Result.IsTeleporting, "busy")
		expect(gaveUp).toEqual({})
	end)

	it("lets a newer teleport replace a retry that is still waiting", function()
		local player = group(5)[1]
		Teleporter.teleport(50, { player }, nil)
		TeleportService.TeleportInitFailed:Fire(player, Result.Failure, "try again")
		Teleporter.teleport(60, { player }, nil) -- the player picked another place meanwhile
		local before = #TeleportService.calls
		MockRoblox.advance(30)
		expect(#TeleportService.calls).toBe(before)
		expect(TeleportService.calls[before].placeId).toBe(60)
	end)

	it("retries one player's transient failure and stops when they leave", function()
		local player = group(6)[1]
		Teleporter.teleport(50, { player }, nil)
		TeleportService.TeleportInitFailed:Fire(player, Result.Flooded, "busy")
		MockRoblox.removePlayer(player)
		local before = #TeleportService.calls
		MockRoblox.advance(30)
		expect(#TeleportService.calls).toBe(before)
	end)

	it("refuses an empty group", function()
		local before = #TeleportService.calls
		expect(Teleporter.teleport(50, {}, nil)).toBe(false)
		MockRoblox.advance(30)
		expect(#TeleportService.calls).toBe(before)
	end)
end)

if TestKit.run().failed > 0 then
	error("CrossServer tests failed")
end
