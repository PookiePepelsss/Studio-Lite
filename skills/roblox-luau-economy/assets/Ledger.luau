--!strict
-- The only way balances and items change. Server-only.
-- A change is validated in full, then applied in one synchronous block (no yields),
-- and recorded by transaction id so a retried transaction is a no-op.

export type ItemRecord = {
	id: string, -- GUID; ownership moves, the id never repeats
	kind: string, -- catalog key, e.g. "Sword"
	createdAt: number, -- os.time()
	origin: string, -- transaction type that created it, for audits
}

-- One side of a trade that is being saved (TradeSave.luau): what comes back if it fails, and what
-- arrives if it succeeds. The offered things have already left the wallet.
export type PendingTrade = { refund: Change, gain: Change }

export type Wallet = {
	balances: { [string]: number }, -- currency -> amount
	stacks: { [string]: number }, -- stackable kind -> count
	items: { [string]: ItemRecord }, -- unique items by id
	applied: { [string]: number }, -- transaction id -> os.time() when applied
	appliedOrder: { string }, -- the same ids, oldest first, so pruning never scans the map
	recent: { { id: string, at: number, reason: string } }, -- bounded history for audits
	claims: { [string]: number }?, -- ids of once-ever changes (codes, starter packs); never pruned
	pendingTrades: { [string]: PendingTrade }?, -- trade id -> outcome not settled yet
}

export type Change = {
	reason: string, -- transaction type: "shop:Sword", "trade", "receipt", "reward:daily"
	balances: { [string]: number }?, -- integer deltas
	stacks: { [string]: number }?, -- integer deltas
	addItems: { ItemRecord }?,
	removeItems: { string }?, -- item ids
	-- Remember this id forever. `applied` keeps only the newest ids, so without this a player could
	-- redeem a code, push its id out with small purchases, and redeem it again.
	once: boolean?,
}

export type Limits = {
	maxBalance: number,
	maxStack: number,
	keepApplied: number, -- transaction ids to remember; retries come within minutes, so hundreds are plenty
	keepRecent: number,
}

local function isWholeNumber(value: number): boolean
	return value == value and value % 1 == 0 and math.abs(value) < 2 ^ 52
end

local function newWallet(): Wallet
	return { balances = {}, stacks = {}, items = {}, applied = {}, appliedOrder = {}, recent = {} }
end

-- `id` is for tests and imports; normally a GUID is generated.
local function newItem(kind: string, origin: string, id: string?): ItemRecord
	local itemId = id or game:GetService("HttpService"):GenerateGUID(false)
	return { id = itemId, kind = kind, createdAt = os.time(), origin = origin }
end

-- Wallets saved before appliedOrder existed get it rebuilt once, oldest first.
local function orderOf(wallet: Wallet): { string }
	local existing = (wallet :: any).appliedOrder :: { string }?
	if existing then
		return existing
	end
	local rebuilt: { string } = {}
	for id in wallet.applied do
		rebuilt[#rebuilt + 1] = id
	end
	table.sort(rebuilt, function(a: string, b: string): boolean
		return wallet.applied[a] < wallet.applied[b]
	end)
	wallet.appliedOrder = rebuilt
	return rebuilt
end

-- Removes the first `count` entries of an array in one shift.
local function dropFront(list: { any }, count: number)
	local length = #list
	table.move(list, count + 1, length, 1)
	for index = length - count + 1, length do
		list[index] = nil
	end
end

-- Checks the whole change against the wallet without modifying anything.
local function validate(wallet: Wallet, change: Change, limits: Limits): (boolean, string?)
	for currency, delta in change.balances or {} do
		if not isWholeNumber(delta) then
			return false, `bad delta for {currency}`
		end
		local result = (wallet.balances[currency] or 0) + delta
		if result < 0 then
			return false, `insufficient {currency}`
		end
		-- Only gains are capped: after a limit is lowered, richer players must still be able to spend.
		if delta > 0 and result > limits.maxBalance then
			return false, `{currency} over limit`
		end
	end
	for kind, delta in change.stacks or {} do
		if not isWholeNumber(delta) then
			return false, `bad delta for {kind}`
		end
		local result = (wallet.stacks[kind] or 0) + delta
		if result < 0 then
			return false, `not enough {kind}`
		end
		if delta > 0 and result > limits.maxStack then
			return false, `{kind} over limit`
		end
	end
	local removing: { [string]: boolean } = {}
	for _, itemId in change.removeItems or {} do
		if wallet.items[itemId] == nil or removing[itemId] then
			return false, "item not owned"
		end
		removing[itemId] = true
	end
	local adding: { [string]: boolean } = {}
	for _, item in change.addItems or {} do
		if wallet.items[item.id] ~= nil and not removing[item.id] then
			return false, "item id already present"
		end
		if adding[item.id] then
			return false, "duplicate item id in change"
		end
		adding[item.id] = true
	end
	return true, nil
end

local function forget(wallet: Wallet, limits: Limits)
	local recentExcess = #wallet.recent - limits.keepRecent
	if recentExcess > 0 then
		dropFront(wallet.recent, recentExcess)
	end
	-- Prune in batches (10% slack) so the shift cost is paid rarely, not on every transaction.
	local order = orderOf(wallet)
	local slack = math.max(1, limits.keepApplied // 10)
	if #order > limits.keepApplied + slack then
		local excess = #order - limits.keepApplied
		for index = 1, excess do
			wallet.applied[order[index]] = nil
		end
		dropFront(order, excess)
	end
end

-- Must not yield between validate and the end of the write: nothing here yields.
local function commit(wallet: Wallet, transactionId: string, change: Change, limits: Limits)
	for currency, delta in change.balances or {} do
		wallet.balances[currency] = (wallet.balances[currency] or 0) + delta
	end
	for kind, delta in change.stacks or {} do
		local result = (wallet.stacks[kind] or 0) + delta
		wallet.stacks[kind] = if result == 0 then nil else result
	end
	for _, itemId in change.removeItems or {} do
		wallet.items[itemId] = nil
	end
	for _, item in change.addItems or {} do
		wallet.items[item.id] = table.clone(item)
	end
	if change.once then
		local claims = wallet.claims or {}
		claims[transactionId] = os.time()
		wallet.claims = claims
	end
	local order = orderOf(wallet) -- rebuild legacy order before recording, or the new id lands twice
	local now = os.time()
	wallet.applied[transactionId] = now
	order[#order + 1] = transactionId
	wallet.recent[#wallet.recent + 1] = { id = transactionId, at = now, reason = change.reason }
	forget(wallet, limits)
end

local function isApplied(wallet: Wallet, transactionId: string): boolean
	local claims = wallet.claims
	return wallet.applied[transactionId] ~= nil or (claims ~= nil and claims[transactionId] ~= nil)
end

-- Returns ok plus a reason. A transaction id that was already applied returns true, "duplicate".
local function apply(wallet: Wallet, transactionId: string, change: Change, limits: Limits): (boolean, string?)
	if isApplied(wallet, transactionId) then
		return true, "duplicate"
	end
	local ok, reason = validate(wallet, change, limits)
	if not ok then
		return false, reason
	end
	commit(wallet, transactionId, change, limits)
	return true, nil
end

-- Two wallets change together or not at all (trades, gifts). Both are validated before either changes.
local function applyPair(
	first: Wallet,
	firstChange: Change,
	second: Wallet,
	secondChange: Change,
	transactionId: string,
	limits: Limits
): (boolean, string?)
	assert(first ~= second, "applyPair needs two different wallets")
	local firstDone = first.applied[transactionId] ~= nil
	local secondDone = second.applied[transactionId] ~= nil
	if firstDone and secondDone then
		return true, "duplicate"
	end
	if firstDone ~= secondDone then
		return false, "half-applied transaction: investigate before retrying"
	end
	local ok, reason = validate(first, firstChange, limits)
	if not ok then
		return false, reason
	end
	ok, reason = validate(second, secondChange, limits)
	if not ok then
		return false, reason
	end
	commit(first, transactionId, firstChange, limits)
	commit(second, transactionId, secondChange, limits)
	return true, nil
end

return table.freeze({
	newWallet = newWallet,
	newItem = newItem,
	validate = validate,
	isApplied = isApplied,
	apply = apply,
	applyPair = applyPair,
})
