--!strict
local Ledger = require("./Ledger")
local Rewards = require("./Rewards")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local limits: Ledger.Limits = { maxBalance = 1e6, maxStack = 99, keepApplied = 10, keepRecent = 5 }
local ladder: { Ledger.Change } = {
	{ reason = "daily", balances = { Coins = 10 } },
	{ reason = "daily", balances = { Coins = 20 } },
	{ reason = "daily", balances = { Coins = 50 } },
}
local start = 20000 * 86400
local codes: { [string]: Rewards.Code } = {
	SUMMER = { change = { reason = "code", balances = { Coins = 100 } } },
	OLD = { change = { reason = "code", balances = { Coins = 100 } }, expiresAt = start },
}

describe("Daily rewards", function()
	it("climbs the ladder on consecutive days and wraps around", function()
		local wallet, state = Ledger.newWallet(), Rewards.newDaily()
		for day, streak in { 1, 2, 3, 4 } do
			expect(Rewards.claimDaily(wallet, state, ladder, start + day * 86400, limits)).toBe(streak)
		end
		expect(wallet.balances.Coins).toBe(90)
	end)

	it("pays once per day, even at both ends of it", function()
		local wallet, state = Ledger.newWallet(), Rewards.newDaily()
		Rewards.claimDaily(wallet, state, ladder, start, limits)
		expect(Rewards.claimDaily(wallet, state, ladder, start + 86399, limits)).toBeNil()
		expect(wallet.balances.Coins).toBe(10)
	end)

	it("restarts the streak after a missed day, and ignores a clock that runs behind", function()
		local wallet, state = Ledger.newWallet(), Rewards.newDaily()
		Rewards.claimDaily(wallet, state, ladder, start, limits)
		expect(Rewards.claimDaily(wallet, state, ladder, start + 2 * 86400, limits)).toBe(1)
		expect(Rewards.claimDaily(wallet, state, ladder, start + 86400, limits)).toBeNil()
	end)

	it("keeps the day unclaimed when the reward does not fit", function()
		local wallet, state = Ledger.newWallet(), Rewards.newDaily()
		wallet.balances.Coins = limits.maxBalance
		expect(Rewards.claimDaily(wallet, state, ladder, start, limits)).toBeNil()
		wallet.balances.Coins = 0
		expect(Rewards.claimDaily(wallet, state, ladder, start, limits)).toBe(1)
	end)
end)

describe("Codes", function()
	it("works once, whatever the capitals and spaces", function()
		local wallet = Ledger.newWallet()
		expect((Rewards.redeemCode(wallet, codes, "  summer ", start, limits))).toBe(true)
		local ok, reason = Rewards.redeemCode(wallet, codes, "SUMMER", start, limits)
		expect(ok).toBe(false)
		expect(reason).toBe("already redeemed")
		expect(wallet.balances.Coins).toBe(100)
	end)

	it("cannot be redeemed again after many other transactions", function()
		local wallet = Ledger.newWallet()
		Rewards.redeemCode(wallet, codes, "SUMMER", start, limits)
		for index = 1, 200 do
			Ledger.apply(wallet, `buy{index}`, { reason = "shop" }, limits)
		end
		expect(wallet.applied["code:SUMMER"]).toBeNil() -- pruned from the short memory
		expect((Rewards.redeemCode(wallet, codes, "SUMMER", start, limits))).toBe(false)
		expect(wallet.balances.Coins).toBe(100)
	end)

	it("refuses unknown and expired codes", function()
		local wallet = Ledger.newWallet()
		expect((Rewards.redeemCode(wallet, codes, "", start, limits))).toBe(false)
		expect((Rewards.redeemCode(wallet, codes, "OLD", start, limits))).toBe(false)
	end)
end)

if TestKit.run().failed > 0 then
	error("Rewards tests failed")
end
