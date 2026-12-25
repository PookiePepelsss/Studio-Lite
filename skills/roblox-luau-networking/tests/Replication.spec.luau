--!strict
-- Net and Replicator end to end on MockRoblox, with one player acting as the client.
local MockRoblox = require("./MockRoblox")
local Net = require("./Net")
local Replicator = require("./Replicator")
local Schema = require("./Schema")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local violations: { string } = {}
Net.serve({
	{ name = "Buy", validate = Schema.args(Schema.oneOf({ "Sword" })), burst = 3, perSecond = 1 },
	{ name = "Broken", validate = Schema.args(), burst = 5, perSecond = 5 },
	{ name = "Delta", validate = Schema.args(), burst = 0, perSecond = 0 },
	{ name = "Ready", validate = Schema.args(), burst = 2, perSecond = 0.2 },
}, function(_player: Player, remoteName: string, reason: string)
	violations[#violations + 1] = `{remoteName}: {reason}`
end)
local bought = 0
Net.on("Buy", function()
	bought += 1
end)
Net.on("Broken", function()
	error("handler bug")
end)

local remotes = (MockRoblox.services.ReplicatedStorage :: any).Remotes or (MockRoblox.services.ReplicatedStorage :: any):FindFirstChild("Remotes")
local client = MockRoblox.addPlayer(1)
MockRoblox.setLocalPlayer(client)
local state = Replicator.server("Delta", "Ready")

describe("Net", function()
	it("runs the handler for valid calls and rejects bad payloads quietly", function()
		remotes:FindFirstChild("Buy"):FireServer("Sword")
		expect(bought).toBe(1)
		remotes:FindFirstChild("Buy"):FireServer("Gun")
		remotes:FindFirstChild("Buy"):FireServer("Sword", 5)
		expect(bought).toBe(1)
		expect(violations).toEqual({ "Buy: invalid payload", "Buy: invalid payload" })
	end)

	it("limits the rate, and bad payloads cost tokens too", function()
		remotes:FindFirstChild("Buy"):FireServer("Sword")
		expect(bought).toBe(1)
		expect(violations[3]).toBe("Buy: rate limit")
		MockRoblox.advance(1.1)
		remotes:FindFirstChild("Buy"):FireServer("Sword")
		expect(bought).toBe(2)
	end)

	it("contains handler errors", function()
		remotes:FindFirstChild("Broken"):FireServer()
		expect(MockRoblox.errors).toEqual({})
		expect(MockRoblox.warnings[#MockRoblox.warnings]).toContain("Broken handler error")
	end)
end)

describe("Replicator", function()
	local view: Replicator.Client
	local seen: { any } = {}

	it("sends one snapshot with shared and own state", function()
		state.setAll("Round", 1)
		state.set(client, "Coins", 10)
		view = Replicator.client("Delta", "Ready")
		expect(view.get("Round")).toBe(1)
		expect(view.get("Coins")).toBe(10)
	end)

	it("sends one delta per frame, only when something changed", function()
		local sent = #remotes:FindFirstChild("Delta").sent
		view.observe("Coins", function(value: any)
			seen[#seen + 1] = value
		end)
		state.set(client, "Coins", 11)
		state.set(client, "Coins", 12)
		state.setAll("Round", 2)
		MockRoblox.advance(0.1)
		expect(#remotes:FindFirstChild("Delta").sent).toBe(sent + 1)
		expect(seen).toEqual({ 10, 12 })
		state.set(client, "Coins", 12) -- same value: nothing to send
		MockRoblox.advance(0.1)
		expect(#remotes:FindFirstChild("Delta").sent).toBe(sent + 1)
	end)

	it("removes keys on the client", function()
		state.set(client, "Coins", nil)
		MockRoblox.advance(0.1)
		expect(view.get("Coins")).toBeNil()
	end)

	it("keeps a player's own value when the shared one changes", function()
		state.setAll("Speed", 16)
		state.set(client, "Speed", 30)
		MockRoblox.advance(0.1)
		state.setAll("Speed", 20)
		MockRoblox.advance(0.1)
		expect(view.get("Speed")).toBe(30)
		state.set(client, "Speed", nil) -- back to the shared value, not to nothing
		MockRoblox.advance(0.1)
		expect(view.get("Speed")).toBe(20)
	end)

	it("resends a table that was changed in place", function()
		local inventory = { Wood = 1 }
		state.set(client, "Inventory", inventory)
		MockRoblox.advance(0.1)
		inventory.Wood = 2
		state.set(client, "Inventory", inventory)
		MockRoblox.advance(0.1)
		expect(view.get("Inventory")).toEqual({ Wood = 2 })
	end)

	it("lets an observer subscribe or unsubscribe while being notified", function()
		local stop: () -> ()
		local calls = 0
		stop = view.observe("Round", function()
			calls += 1
			if stop then
				stop()
				for _ = 1, 20 do
					view.observe("Round", function() end)
				end
			end
		end)
		state.setAll("Round", 3)
		MockRoblox.advance(0.1)
		expect(calls).toBe(2)
		expect(MockRoblox.errors).toEqual({})
	end)
end)

if TestKit.run().failed > 0 then
	error("Replication tests failed")
end
