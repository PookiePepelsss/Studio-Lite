--!strict
-- Saves a trade so that a crash, a leave, or a DataStore failure at any moment ends as "both
-- sides" or "neither side", never one. Server-only.
--
-- 1. stage (no yield): offered things leave both wallets and become a pending entry in each.
-- 2. finish: save both records, then write one decision to the journal. That single write is the
--    moment the trade happens.
-- 3. Each side settles its pending entry by the decision: gain, or refund.
-- resolve does step 3 on every load, for entries a crash left behind. It writes "aborted" when no
-- decision exists yet: just dropping the entry would let a slow first server still commit, and
-- the refund plus the late gain would be a dupe.

local Ledger = require(script.Parent.Ledger)
local Trade = require(script.Parent.Trade)

type Decision = "committed" | "aborted"

export type Config = {
	journal: any, -- a DataStore of its own, e.g. "TradeJournal_v1"
	attempts: number, -- tries per decision
	wait: (seconds: number) -> (), -- task.wait
	keepApplied: number, -- as in your Ledger limits
	keepRecent: number,
}

export type Party = {
	wallet: Ledger.Wallet,
	save: () -> boolean, -- true only when the record is known to be stored, e.g. PlayerData.saveNow
}

export type Result = Decision | "unknown" -- unknown: journal unreachable; call resolve later

export type TradeSave = {
	stage: (id: string, first: Trade.Side, second: Trade.Side) -> (boolean, string?),
	finish: (id: string, first: Party, second: Party) -> Result,
	resolve: (wallet: Ledger.Wallet) -> boolean, -- true when nothing is left pending
}

local function new(config: Config): TradeSave
	-- A settled trade must never bounce off a cap: the value would have nowhere to go.
	local uncapped: Ledger.Limits = {
		maxBalance = 2 ^ 52 - 1,
		maxStack = 2 ^ 52 - 1,
		keepApplied = config.keepApplied,
		keepRecent = config.keepRecent,
	}

	local function recordsOf(side: Trade.Side): { Ledger.ItemRecord }
		local records: { Ledger.ItemRecord } = {}
		for _, itemId in side.offer.items do
			records[#records + 1] = side.wallet.items[itemId]
		end
		return records
	end

	local function negated(amounts: { [string]: number }): { [string]: number }
		local result: { [string]: number } = {}
		for key, amount in amounts do
			result[key] = -amount
		end
		return result
	end

	local function receiving(offer: Trade.Offer, items: { Ledger.ItemRecord }, reason: string): Ledger.Change
		return { reason = reason, balances = table.clone(offer.balances), stacks = table.clone(offer.stacks), addItems = items }
	end

	local function giving(offer: Trade.Offer): Ledger.Change
		return { reason = "trade:out", balances = negated(offer.balances), stacks = negated(offer.stacks), removeItems = offer.items }
	end

	local function hold(id: string, side: Trade.Side, other: Trade.Side, own: { Ledger.ItemRecord }, theirs: { Ledger.ItemRecord })
		Ledger.apply(side.wallet, `{id}:out`, giving(side.offer), uncapped)
		local pending = side.wallet.pendingTrades or {}
		pending[id] = { refund = receiving(side.offer, own, "trade:refund"), gain = receiving(other.offer, theirs, "trade:in") }
		side.wallet.pendingTrades = pending
	end

	local function stage(id: string, first: Trade.Side, second: Trade.Side): (boolean, string?)
		for _, side in { first, second } do
			local ok, reason = Ledger.validate(side.wallet, giving(side.offer), uncapped)
			if not ok then
				return false, reason
			end
		end
		local firstItems, secondItems = recordsOf(first), recordsOf(second)
		hold(id, first, second, firstItems, secondItems)
		hold(id, second, first, secondItems, firstItems)
		return true, nil
	end

	-- The first decision written wins, whoever writes it. Nil when the journal cannot be reached.
	local function decide(id: string, wanted: Decision): Decision?
		for attempt = 1, config.attempts do
			local decision: Decision? = nil
			local ok = pcall(function()
				config.journal:UpdateAsync(`Trade_{id}`, function(old: any): any
					if old then
						decision = old.state
						return nil
					end
					decision = wanted
					return { state = wanted, at = os.time() }
				end)
			end)
			if ok and decision then
				return decision
			end
			if attempt < config.attempts then
				config.wait(2 ^ (attempt - 1) + math.random())
			end
		end
		return nil
	end

	-- The gain and the removal of the pending entry land in the same save, so this happens once.
	local function settle(wallet: Ledger.Wallet, id: string, decision: Decision)
		local pending = wallet.pendingTrades
		local entry = if pending then pending[id] else nil
		if pending and entry then
			pending[id] = nil
			local change = if decision == "committed" then entry.gain else entry.refund
			assert(Ledger.apply(wallet, `{id}:{decision}`, change, uncapped))
		end
	end

	local function finish(id: string, first: Party, second: Party): Result
		local saved = first.save() and second.save()
		local decision = decide(id, if saved then "committed" else "aborted")
		if not decision then
			return "unknown" -- both sides keep their pending entry; nothing is lost or doubled
		end
		settle(first.wallet, id, decision)
		settle(second.wallet, id, decision)
		first.save() -- a failure here is harmless: the next load settles again from the journal
		second.save()
		return decision
	end

	local function resolve(wallet: Ledger.Wallet): boolean
		local clean = true
		for id in table.clone(wallet.pendingTrades or {}) do
			local decision = decide(id, "aborted")
			if decision then
				settle(wallet, id, decision)
			else
				clean = false
			end
		end
		return clean
	end

	return { stage = stage, finish = finish, resolve = resolve }
end

return table.freeze({ new = new })
