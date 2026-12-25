--!strict
-- Trade state machine: scams, double offers, escrow, expiry. Players are plain tables here.
local Ledger = require("./Ledger")
local TestKit = require("./TestKit")
local Trade = require("./Trade")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local limits: Ledger.Limits = { maxBalance = 1e9, maxStack = 999, keepApplied = 100, keepRecent = 20 }
local nextId = 0

type Setup = { a: any, b: any, wallets: { [any]: Ledger.Wallet }, trade: any }

local function setup(lifetime: number?): Setup
	nextId += 1
	local a, b = { name = "a" } :: any, { name = "b" } :: any
	local walletA, walletB = Ledger.newWallet(), Ledger.newWallet()
	Ledger.apply(walletA, "seed", { reason = "seed", balances = { Coins = 100 }, addItems = { Ledger.newItem("Sword", "seed", `sword{nextId}`) } }, limits)
	Ledger.apply(walletB, "seed", { reason = "seed", balances = { Coins = 500 } }, limits)
	local trade = Trade.open(a, b, lifetime or 60, `trade{nextId}`)
	return { a = a, b = b, wallets = { [a] = walletA, [b] = walletB }, trade = trade :: any }
end

local function offer(coins: number?, items: { string }?): any
	return { balances = if coins then { Coins = coins } else {}, stacks = {}, items = items or {} }
end

describe("Trade", function()
	it("moves both sides exactly once", function()
		local s = setup()
		local sword = next(s.wallets[s.a].items) :: string
		expect((Trade.setOffer(s.trade, s.a, offer(nil, { sword }), s.wallets[s.a]))).toBe(true)
		expect((Trade.setOffer(s.trade, s.b, offer(200), s.wallets[s.b]))).toBe(true)
		expect(Trade.accept(s.trade, s.a, s.trade.revision, s.wallets, limits)).toBe("waiting")
		expect(Trade.accept(s.trade, s.b, s.trade.revision, s.wallets, limits)).toBe("committed")
		expect(s.wallets[s.a].balances.Coins).toBe(300)
		expect(s.wallets[s.b].balances.Coins).toBe(300)
		expect(s.wallets[s.a].items[sword]).toBeNil()
		expect(s.wallets[s.b].items[sword]).toBeTruthy()
		expect(Trade.accept(s.trade, s.b, s.trade.revision, s.wallets, limits)).toBe("trade not open")
	end)

	it("refuses an accept for an offer the player has not seen", function()
		local s = setup()
		local sword = next(s.wallets[s.a].items) :: string
		Trade.setOffer(s.trade, s.a, offer(nil, { sword }), s.wallets[s.a])
		Trade.setOffer(s.trade, s.b, offer(200), s.wallets[s.b])
		local seen = s.trade.revision
		-- The scam: take the sword back and accept, just before the victim's click arrives.
		Trade.setOffer(s.trade, s.a, offer(1), s.wallets[s.a])
		Trade.accept(s.trade, s.a, s.trade.revision, s.wallets, limits)
		expect(Trade.accept(s.trade, s.b, seen, s.wallets, limits)).toBe("offer changed")
		expect(s.wallets[s.b].balances.Coins).toBe(500)
		Trade.cancel(s.trade)
	end)

	it("allows one open trade per player", function()
		local s = setup()
		local third = { name = "c" } :: any
		local second, reason = Trade.open(s.a, third, 60, "other")
		expect(second).toBeNil()
		expect(reason).toBe("a player is already trading")
		Trade.cancel(s.trade)
		local later = Trade.open(s.a, third, 60, "other2")
		expect(later).toBeTruthy()
		Trade.cancel(later :: any)
	end)

	it("fails safely when the coins were spent after the offer", function()
		local s = setup()
		Trade.setOffer(s.trade, s.b, offer(500), s.wallets[s.b])
		Ledger.apply(s.wallets[s.b], "shop", { reason = "shop", balances = { Coins = -400 } }, limits)
		Trade.accept(s.trade, s.a, s.trade.revision, s.wallets, limits)
		expect(Trade.accept(s.trade, s.b, s.trade.revision, s.wallets, limits)).toBe("insufficient Coins")
		expect(s.wallets[s.a].balances.Coins).toBe(100)
		expect(s.wallets[s.b].balances.Coins).toBe(100)
	end)

	it("rejects offers of things not owned, negative, or fractional", function()
		local s = setup()
		expect((Trade.setOffer(s.trade, s.a, offer(101), s.wallets[s.a]))).toBe(false)
		expect((Trade.setOffer(s.trade, s.a, offer(-5), s.wallets[s.a]))).toBe(false)
		expect((Trade.setOffer(s.trade, s.a, offer(0.5), s.wallets[s.a]))).toBe(false)
		expect((Trade.setOffer(s.trade, s.a, offer(0 / 0), s.wallets[s.a]))).toBe(false)
		expect((Trade.setOffer(s.trade, s.a, offer(nil, { "nope" }), s.wallets[s.a]))).toBe(false)
		Trade.cancel(s.trade)
	end)

	it("cancels when it expires and frees both players", function()
		local s = setup(-1)
		Trade.sweep()
		expect(s.trade.state).toBe("cancelled")
		local again = Trade.open(s.a, s.b, 60, "again")
		expect(again).toBeTruthy()
		Trade.cancel(again :: any)
	end)

	it("keeps its own copy of an offer", function()
		local s = setup()
		local mine = offer(10)
		Trade.setOffer(s.trade, s.a, mine, s.wallets[s.a])
		mine.balances.Coins = 0
		expect(s.trade.offers[s.a].balances.Coins).toBe(10)
		Trade.cancel(s.trade)
	end)

	it("finds a player's open trade, so PlayerRemoving can cancel it", function()
		local s = setup()
		expect(Trade.forPlayer(s.a)).toBe(s.trade)
		Trade.cancel(s.trade)
		expect(Trade.forPlayer(s.a)).toBeNil()
	end)

	it("knows which items are held in a trade", function()
		local s = setup()
		local sword = next(s.wallets[s.a].items) :: string
		Trade.setOffer(s.trade, s.a, offer(nil, { sword }), s.wallets[s.a])
		expect(Trade.isLocked(sword)).toBe(true)
		Trade.cancel(s.trade)
		expect(Trade.isLocked(sword)).toBe(false)
	end)

	it("cancels when a player leaves", function()
		local s = setup()
		Trade.onPlayerLeft(s.trade, s.a)
		expect(s.trade.state).toBe("cancelled")
	end)
end)

describe("Trade under random play", function()
	it("keeps every coin and item exactly once, in 200 random markets", function()
		for seed = 1, 200 do
			math.randomseed(seed)
			local players: { any } = {}
			local wallets: { [any]: Ledger.Wallet } = {}
			for index = 1, 4 do
				local player = { name = `s{seed}p{index}` } :: any
				local wallet = Ledger.newWallet()
				Ledger.apply(wallet, "seed", {
					reason = "seed",
					balances = { Coins = 100 },
					stacks = { Potion = 5 },
					addItems = { Ledger.newItem("Sword", "seed", `s{seed}i{index}`) },
				}, limits)
				players[index], wallets[player] = player, wallet
			end
			for step = 1, 80 do
				local player = players[math.random(1, 4)]
				local other = players[math.random(1, 4)]
				local trade = Trade.forPlayer(player)
				if not trade then
					Trade.open(player, other, 60, `s{seed}t{step}`)
				elseif math.random() < 0.5 then
					local items: { string } = {}
					for itemId in wallets[player].items do
						if math.random() < 0.5 then
							items[#items + 1] = itemId
						end
					end
					Trade.setOffer(trade, player, { balances = { Coins = math.random(1, 120) }, stacks = { Potion = math.random(1, 6) }, items = items }, wallets[player])
				elseif math.random() < 0.9 then
					Trade.accept(trade, player, trade.revision - math.random(0, 1), wallets, limits)
				else
					Trade.onPlayerLeft(trade, player)
				end
			end
			local coins, potions = 0, 0
			local seen: { [string]: boolean } = {}
			local items = 0
			for _, player in players do
				local wallet = wallets[player]
				coins += wallet.balances.Coins or 0
				potions += wallet.stacks.Potion or 0
				for itemId in wallet.items do
					assert(not seen[itemId], `seed {seed}: {itemId} exists twice`)
					seen[itemId] = true
					items += 1
				end
				local open = Trade.forPlayer(player)
				if open then
					Trade.cancel(open)
				end
			end
			assert(coins == 400 and potions == 20 and items == 4, `seed {seed}: totals {coins} {potions} {items}`)
			for itemId in seen do
				assert(not Trade.isLocked(itemId), `seed {seed}: {itemId} is still locked`)
			end
		end
	end)
end)

local result = TestKit.run()
assert(result.failed == 0, `{result.failed} Trade tests failed`)
