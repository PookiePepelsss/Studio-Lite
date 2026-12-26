--!strict
-- RateLimiter, Violations, MovementGuard, and Retry on MockRoblox.
local MockRoblox = require("./MockRoblox")
local MovementGuard = require("./MovementGuard")
local RateLimiter = require("./RateLimiter")
local Retry = require("./Retry")
local TestKit = require("./TestKit")
local Violations = require("./Violations")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local nextId = 0
local function join(): any
	nextId += 1
	return MockRoblox.addPlayer(nextId)
end

describe("RateLimiter", function()
	it("allows a burst, then the steady rate", function()
		local limiter = RateLimiter.new({ burst = 3, perSecond = 2 })
		local player = join()
		for _, expected in { true, true, true, false } do
			expect(limiter.allow(player)).toBe(expected)
		end
		MockRoblox.advance(0.55)
		expect(limiter.allow(player)).toBe(true)
		expect(limiter.allow(player)).toBe(false)
	end)
	it("ignores calls that arrive after the player left", function()
		local limiter = RateLimiter.new({ burst = 3, perSecond = 2 })
		local player = join()
		MockRoblox.removePlayer(player)
		expect(limiter.allow(player)).toBe(false)
	end)
end)

describe("Violations", function()
	it("never kicks someone who trips a check now and then", function()
		local player = join()
		for _ = 1, 200 do
			Violations.flag(player, "lag")
			MockRoblox.advance(20)
		end
		expect(#player.kicks).toBe(0)
	end)
	it("kicks a steady cheat once", function()
		local player = join()
		for _ = 1, 60 do
			Violations.flag(player, "speed")
			MockRoblox.advance(0.5)
		end
		expect(#player.kicks).toBe(1)
	end)
end)

describe("MovementGuard", function()
	local caught: { string } = {}
	local guard = MovementGuard.start({
		speedTolerance = 1.5,
		storedSeconds = 1,
		riseStudsPerSecond = 60,
		onViolation = function(_player: Player, kind: string)
			caught[#caught + 1] = kind
		end,
	})

	-- Moves for `seconds`, with the position reaching the server only `updates` times a second.
	local function move(root: any, seconds: number, speed: number, updates: number, up: number?)
		for _ = 1, math.floor(seconds * updates) do
			root.Position += MockRoblox.Vector3.new(speed / updates, (up or 0) / updates, 0)
			MockRoblox.advance(1 / updates)
		end
	end

	local function spawnPlayer(): (any, any, any)
		table.clear(caught)
		local player = join()
		local _, humanoid, root = MockRoblox.addCharacter(player)
		MockRoblox.advance(4) -- past the spawn grace
		return player, humanoid, root
	end

	it("leaves normal running alone, smooth or in laggy bursts", function()
		local _, _, root = spawnPlayer()
		move(root, 20, 16, 60)
		move(root, 20, 16, 20)
		move(root, 20, 16, 2) -- half a second of movement arriving at once
		expect(caught).toEqual({})
		expect(root.Position.X > 900).toBe(true)
	end)

	it("follows WalkSpeed set by the server", function()
		local _, humanoid, root = spawnPlayer()
		humanoid.WalkSpeed = 60
		move(root, 10, 60, 20)
		expect(caught).toEqual({})
	end)

	it("pulls back a speed hack and a teleport", function()
		local _, _, root = spawnPlayer()
		move(root, 5, 50, 20)
		expect(#caught > 0).toBe(true)
		expect(root.Position.X < 160).toBe(true) -- 250 studs were attempted
		table.clear(caught)
		MockRoblox.advance(2)
		local before = root.Position.X
		root.Position += MockRoblox.Vector3.new(500, 0, 0)
		MockRoblox.advance(0.1)
		expect(caught).toEqual({ "speed" })
		expect(root.Position.X).toBe(before)
	end)

	it("catches flying up, allows jumping and falling", function()
		local _, _, root = spawnPlayer()
		move(root, 0.4, 0, 20, 18) -- a jump
		move(root, 3, 0, 20, -150) -- a long fall
		expect(caught).toEqual({})
		move(root, 4, 0, 20, 120)
		expect(caught[1]).toBe("rise")
	end)

	it("allows a teleport the game announced", function()
		local player, _, root = spawnPlayer()
		guard.allow(player, 1)
		root.Position += MockRoblox.Vector3.new(800, 0, 0)
		MockRoblox.advance(2)
		expect(caught).toEqual({})
		expect(root.Position.X).toBe(800)
	end)

	it("does not punish a respawn far away", function()
		local player = spawnPlayer()
		MockRoblox.addCharacter(player, MockRoblox.Vector3.new(5000, 0, 0))
		MockRoblox.advance(5)
		expect(caught).toEqual({})
		guard.stop()
	end)
end)

describe("Retry", function()
	it("retries transient errors and returns the result", function()
		local calls = 0
		local ok, value = MockRoblox.run(function()
			return Retry.run({ maxAttempts = 4, baseDelaySeconds = 1 }, function(): number
				calls += 1
				assert(calls == 3, "503")
				return 7
			end)
		end)
		expect(ok).toBe(true)
		expect(value).toBe(7)
	end)
	it("stops at once on a permanent error", function()
		local calls = 0
		local ok, message = MockRoblox.run(function()
			return Retry.run({
				maxAttempts = 4,
				baseDelaySeconds = 1,
				isTransient = function(text: string): boolean
					return string.find(text, "403") == nil
				end,
			}, function()
				calls += 1
				error("403 forbidden", 0)
			end)
		end)
		expect(ok).toBe(false)
		expect(message).toBe("403 forbidden")
		expect(calls).toBe(1)
	end)
end)

describe("All of them", function()
	it("run without a script error", function()
		expect(MockRoblox.errors).toEqual({})
	end)
end)

if TestKit.run().failed > 0 then
	error("Protection tests failed")
end
