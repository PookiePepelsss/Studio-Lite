--!strict
-- Unit tests for assets/Ledger.luau using roblox-luau-testing's TestKit.
-- Runs in the Luau CLI (CI copies TestKit and Ledger next to this file) or in Studio.
-- Items get explicit ids here, so no HttpService is needed outside Roblox.
local TestKit = require("./TestKit")
local Ledger = require("./Ledger")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local limits: Ledger.Limits = { maxBalance = 1000000, maxStack = 99, keepApplied = 20, keepRecent = 5 }

local function walletWith(coins: number): Ledger.Wallet
	local wallet = Ledger.newWallet()
	wallet.balances.Coins = coins
	return wallet
end

describe("Ledger.apply", function()
	it("applies a valid purchase", function()
		local wallet = walletWith(100)
		local ok = Ledger.apply(wallet, "tx1", {
			reason = "shop:Sword",
			balances = { Coins = -60 },
			addItems = { Ledger.newItem("Sword", "shop", "item-1") },
		}, limits)
		expect(ok).toBe(true)
		expect(wallet.balances.Coins).toBe(40)
		expect(wallet.items["item-1"].kind).toBe("Sword")
	end)

	it("rejects overspending and changes nothing", function()
		local wallet = walletWith(10)
		local ok, reason = Ledger.apply(wallet, "tx1", { reason = "shop", balances = { Coins = -60 } }, limits)
		expect(ok).toBe(false)
		expect(reason).toBe("insufficient Coins")
		expect(wallet.balances.Coins).toBe(10)
		expect(wallet.applied.tx1).toBeNil()
	end)

	it("treats a repeated transaction id as a no-op (receipt retry)", function()
		local wallet = walletWith(0)
		local change: Ledger.Change = { reason = "receipt", balances = { Coins = 500 } }
		Ledger.apply(wallet, "purchase-42", change, limits)
		local ok, reason = Ledger.apply(wallet, "purchase-42", change, limits)
		expect(ok).toBe(true)
		expect(reason).toBe("duplicate")
		expect(wallet.balances.Coins).toBe(500)
	end)

	it("rejects fractional, NaN, and over-limit deltas", function()
		local wallet = walletWith(100)
		expect((Ledger.apply(wallet, "a", { reason = "x", balances = { Coins = 0.5 } }, limits))).toBe(false)
		expect((Ledger.apply(wallet, "b", { reason = "x", balances = { Coins = 0 / 0 } }, limits))).toBe(false)
		expect((Ledger.apply(wallet, "c", { reason = "x", balances = { Coins = 2000000 } }, limits))).toBe(false)
		expect(wallet.balances.Coins).toBe(100)
	end)

	it("rejects removing an unowned item and adding a duplicate id", function()
		local wallet = walletWith(0)
		Ledger.apply(wallet, "t1", { reason = "grant", addItems = { Ledger.newItem("Sword", "grant", "dup") } }, limits)
		expect((Ledger.apply(wallet, "t2", { reason = "sell", removeItems = { "nope" } }, limits))).toBe(false)
		expect((Ledger.apply(wallet, "t3", { reason = "grant", addItems = { Ledger.newItem("Axe", "grant", "dup") } }, limits))).toBe(false)
		expect(wallet.items.dup.kind).toBe("Sword")
	end)

	it("removes stack entries that reach zero", function()
		local wallet = walletWith(0)
		Ledger.apply(wallet, "s1", { reason = "loot", stacks = { Potion = 2 } }, limits)
		Ledger.apply(wallet, "s2", { reason = "use", stacks = { Potion = -2 } }, limits)
		expect(wallet.stacks.Potion).toBeNil()
		expect((Ledger.apply(wallet, "s3", { reason = "use", stacks = { Potion = -1 } }, limits))).toBe(false)
	end)
end)

describe("Ledger.applyPair", function()
	it("moves an item and coins atomically", function()
		local seller, buyer = walletWith(0), walletWith(300)
		local sword = Ledger.newItem("Sword", "grant", "sword-1")
		Ledger.apply(seller, "g", { reason = "grant", addItems = { sword } }, limits)
		local ok = Ledger.applyPair(
			seller,
			{ reason = "trade", balances = { Coins = 250 }, removeItems = { "sword-1" } },
			buyer,
			{ reason = "trade", balances = { Coins = -250 }, addItems = { sword } },
			"trade-1",
			limits
		)
		expect(ok).toBe(true)
		expect(seller.items["sword-1"]).toBeNil()
		expect(buyer.items["sword-1"].kind).toBe("Sword")
		expect(seller.balances.Coins + buyer.balances.Coins).toBe(300)
	end)

	it("changes neither side when one side is invalid", function()
		local seller, buyer = walletWith(0), walletWith(10)
		local sword = Ledger.newItem("Sword", "grant", "sword-2")
		Ledger.apply(seller, "g", { reason = "grant", addItems = { sword } }, limits)
		local ok = Ledger.applyPair(
			seller,
			{ reason = "trade", balances = { Coins = 250 }, removeItems = { "sword-2" } },
			buyer,
			{ reason = "trade", balances = { Coins = -250 }, addItems = { sword } },
			"trade-2",
			limits
		)
		expect(ok).toBe(false)
		expect(seller.items["sword-2"].kind).toBe("Sword")
		expect(buyer.balances.Coins).toBe(10)
		expect(seller.applied["trade-2"]).toBeNil()
	end)

	it("refuses a half-applied transaction", function()
		local first, second = walletWith(5), walletWith(5)
		Ledger.apply(first, "half", { reason = "x", balances = { Coins = 1 } }, limits)
		local ok, reason = Ledger.applyPair(first, { reason = "x" }, second, { reason = "x" }, "half", limits)
		expect(ok).toBe(false)
		expect(reason).toBe("half-applied transaction: investigate before retrying")
	end)
end)

describe("Ledger history bounds", function()
	it("keeps applied ids bounded and oldest-first, forgetting the oldest", function()
		local wallet = walletWith(0)
		for index = 1, 50 do
			Ledger.apply(wallet, `tx{index}`, { reason = "tick", balances = { Coins = 1 } }, limits)
		end
		expect(#wallet.appliedOrder <= limits.keepApplied + limits.keepApplied // 10).toBe(true)
		expect(wallet.applied.tx1).toBeNil()
		expect(wallet.applied.tx50).never.toBeNil()
		expect(wallet.appliedOrder[#wallet.appliedOrder]).toBe("tx50")
		local tracked = 0
		for _ in wallet.applied do
			tracked += 1
		end
		expect(tracked).toBe(#wallet.appliedOrder)
		expect(#wallet.recent).toBe(limits.keepRecent)
		expect(wallet.recent[#wallet.recent].id).toBe("tx50")
	end)

	it("rebuilds appliedOrder for wallets saved before it existed", function()
		local legacy = { balances = { Coins = 5 }, stacks = {}, items = {}, applied = { old2 = 2, old1 = 1 }, recent = {} }
		local wallet = legacy :: any
		Ledger.apply(wallet, "new", { reason = "x", balances = { Coins = 1 } }, limits)
		expect(wallet.appliedOrder).toEqual({ "old1", "old2", "new" })
	end)
end)

describe("Ledger limits", function()
	it("still lets players spend when they hold more than a lowered limit", function()
		local wallet = walletWith(5)
		wallet.balances.Coins = limits.maxBalance + 500
		wallet.stacks.Arrow = limits.maxStack + 50
		expect((Ledger.apply(wallet, "spend", { reason = "shop", balances = { Coins = -100 }, stacks = { Arrow = -1 } }, limits))).toBe(true)
		expect((Ledger.apply(wallet, "gain", { reason = "x", balances = { Coins = 1 } }, limits))).toBe(false)
	end)
end)

local result = TestKit.run()
assert(result.failed == 0, `{result.failed} Ledger tests failed`)
