--!strict
-- Crashes a trade at every possible moment and checks that nothing is lost or doubled.
local Ledger = require("./Ledger")
local MockDataStore = require("./MockDataStore")
local TestKit = require("./TestKit")
local Trade = require("./Trade")
local TradeSave = require("./TradeSave")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local limits: Ledger.Limits = { maxBalance = 1000, maxStack = 99, keepApplied = 50, keepRecent = 10 }
local nextId = 0

local stepping = false

local function pause()
	if stepping then
		coroutine.yield() -- every store call and every wait is a place where the server can die
	end
end

local function step(thread: thread)
	stepping = true
	assert(coroutine.resume(thread))
	stepping = false
end

local function newWorld(): any
	nextId += 1
	local records = MockDataStore.new({ latencySeconds = 1, wait = pause }) :: any
	local journal = MockDataStore.new({ latencySeconds = 1, wait = pause }) :: any
	local a, b = Ledger.newWallet(), Ledger.newWallet()
	Ledger.apply(a, "seed", { reason = "seed", balances = { Coins = 100 }, addItems = { Ledger.newItem("Sword", "seed", `sword{nextId}`) } }, limits)
	Ledger.apply(b, "seed", { reason = "seed", balances = { Coins = 300 }, stacks = { Potion = 3 } }, limits)
	records.data.A = { wallet = a, owner = 1 }
	records.data.B = { wallet = b, owner = 1 }
	return { records = records, journal = journal, id = `trade{nextId}` }
end

-- One server's view: loads take ownership, and a save counts only while it still owns the record.
local function newServer(world: any, number: number): any
	local service = TradeSave.new({
		journal = world.journal,
		attempts = 3,
		wait = pause,
		keepApplied = 50,
		keepRecent = 10,
	})
	local function load(key: string): Ledger.Wallet
		local wallet: any
		while not wallet do
			pcall(function()
				world.records:UpdateAsync(key, function(old: any): any
					old.owner = number
					wallet = old.wallet
					return old
				end)
			end)
		end
		local copy = {} :: any
		for field, value in wallet do
			copy[field] = value
		end
		return copy
	end
	local function saver(key: string, wallet: Ledger.Wallet): () -> boolean
		return function(): boolean
			local owned = false
			local ok = pcall(function()
				world.records:UpdateAsync(key, function(old: any): any
					owned = old.owner == number
					if not owned then
						return nil
					end
					old.wallet = wallet
					return old
				end)
			end)
			return ok and owned
		end
	end
	return { service = service, load = load, saver = saver }
end

local function startTrade(world: any, server: any): (thread, () -> string?)
	local result: string? = nil
	local a, b = server.load("A"), server.load("B")
	local playerA, playerB = {} :: any, {} :: any
	local trade = Trade.open(playerA, playerB, 60, world.id) :: any
	local sword = next(a.items) :: string
	Trade.setOffer(trade, playerA, { balances = { Coins = 40 }, stacks = {}, items = { sword } }, a)
	Trade.setOffer(trade, playerB, { balances = { Coins = 250 }, stacks = { Potion = 2 }, items = {} }, b)
	local wallets = { [playerA] = a, [playerB] = b }
	Trade.accept(trade, playerA, trade.revision, wallets, limits, server.service.stage)
	local accepted = Trade.accept(trade, playerB, trade.revision, wallets, limits, server.service.stage)
	assert(accepted == "committed", accepted)
	local thread = coroutine.create(function()
		result = server.service.finish(world.id, { wallet = a, save = server.saver("A", a) }, { wallet = b, save = server.saver("B", b) })
	end)
	return thread, function(): string?
		return result
	end
end

-- What a fresh server sees after settling whatever was left behind.
local function finalState(world: any): (Ledger.Wallet, Ledger.Wallet)
	local server = newServer(world, 99)
	local a, b = server.load("A"), server.load("B")
	for _, wallet in { a, b } do
		while not server.service.resolve(wallet) do
		end
	end
	return a, b
end

local function check(world: any, label: string): string
	local a, b = finalState(world)
	local coins = (a.balances.Coins or 0) + (b.balances.Coins or 0)
	local potions = (a.stacks.Potion or 0) + (b.stacks.Potion or 0)
	local swords = (if next(a.items) then 1 else 0) + (if next(b.items) then 1 else 0)
	assert(coins == 400 and potions == 3 and swords == 1, `{label}: coins {coins}, potions {potions}, swords {swords}`)
	local traded = next(b.items) ~= nil
	assert((a.balances.Coins == 310) == traded, `{label}: only one side traded (A has {a.balances.Coins})`)
	return if traded then "traded" else "untouched"
end

describe("TradeSave", function()
	it("completes a normal trade", function()
		local world = newWorld()
		local thread, result = startTrade(world, newServer(world, 1))
		while coroutine.status(thread) ~= "dead" do
			step(thread)
		end
		expect(result()).toBe("committed")
		expect(check(world, "normal")).toBe("traded")
	end)

	it("ends as both or neither when the server dies at any step", function()
		local outcomes: { [string]: number } = {}
		for steps = 0, 14 do
			local world = newWorld()
			local thread = startTrade(world, newServer(world, 1))
			for _ = 1, steps do
				if coroutine.status(thread) ~= "dead" then
					step(thread)
				end
			end
			local outcome = check(world, `crash after step {steps}`)
			outcomes[outcome] = (outcomes[outcome] or 0) + 1
		end
		expect((outcomes.traded or 0) > 0 and (outcomes.untouched or 0) > 0).toBe(true)
	end)

	it("stays correct with random failures, lost answers, and a slow server that wakes up late", function()
		for seed = 1, 500 do
			math.randomseed(seed)
			local world = newWorld()
			local thread = startTrade(world, newServer(world, 1))
			for _, store in { world.records, world.journal } do
				if math.random() < 0.5 then
					store:failNext(math.random(1, 3))
				end
				if math.random() < 0.5 then
					store:loseNextResponses(math.random(1, 3))
				end
			end
			for _ = 1, math.random(0, 12) do
				if coroutine.status(thread) ~= "dead" then
					step(thread)
				end
			end
			-- Player A joins another server, which settles A's side while the first one is frozen.
			local other = newServer(world, 2)
			local a = other.load("A")
			other.service.resolve(a)
			other.saver("A", a)()
			while coroutine.status(thread) ~= "dead" do
				step(thread) -- the first server thaws and carries on
			end
			check(world, `seed {seed}`)
		end
	end)

	it("settles even when the gain goes over the currency cap", function()
		local wallet = Ledger.newWallet()
		local world = newWorld()
		local server = newServer(world, 1)
		wallet.balances.Coins = limits.maxBalance
		wallet.pendingTrades = { t = { refund = { reason = "r", balances = { Coins = 5 } }, gain = { reason = "g" } } }
		expect(server.service.resolve(wallet)).toBe(true)
		expect(wallet.balances.Coins).toBe(limits.maxBalance + 5)
	end)
end)

if TestKit.run().failed > 0 then
	error("TradeSave tests failed")
end
