--!strict
-- Server-side trade state machine with escrow locks.
-- Offers can change only while open; any change clears both acceptances and raises the revision,
-- so an accept for an offer the player has not seen is refused. Commit re-validates ownership and applies both sides through Ledger.applyPair with no yield in between.

local Ledger = require(script.Parent.Ledger)

export type Offer = {
	balances: { [string]: number }, -- currency -> amount given (positive)
	stacks: { [string]: number }, -- kind -> count given (positive)
	items: { string }, -- unique item ids given
}

export type Side = { wallet: Ledger.Wallet, offer: Offer }

export type Trade = {
	id: string,
	players: { Player }, -- exactly two
	offers: { [Player]: Offer },
	accepted: { [Player]: boolean },
	state: "open" | "committed" | "cancelled",
	revision: number, -- goes up on every offer change; an accept must name the current one
	expiresAt: number, -- os.clock() deadline; an unfinished trade is cancelled after it
}

-- Item id -> trade id. An item can sit in one open trade at a time.
local lockedItems: { [string]: string } = {}
-- Player -> their open trade. One open trade per player, so the same coins cannot be offered twice.
local openByPlayer: { [Player]: Trade } = {}
-- Every open trade, for the expiry sweep.
local openTrades: { [string]: Trade } = {}

local function emptyOffer(): Offer
	return { balances = {}, stacks = {}, items = {} }
end

-- Ends a trade's open life: releases item locks and the per-player slots.
local function close(trade: Trade, state: "committed" | "cancelled")
	trade.state = state
	for _, offer in trade.offers do
		for _, itemId in offer.items do
			if lockedItems[itemId] == trade.id then
				lockedItems[itemId] = nil
			end
		end
	end
	for _, player in trade.players do
		if openByPlayer[player] == trade then
			openByPlayer[player] = nil
		end
	end
	openTrades[trade.id] = nil
end

-- Returns nil plus a reason when either player already has an open trade.
-- `id` is for tests; normally a GUID is generated.
local function open(first: Player, second: Player, lifetimeSeconds: number, id: string?): (Trade?, string?)
	if first == second then
		return nil, "cannot trade with yourself"
	end
	if openByPlayer[first] or openByPlayer[second] then
		return nil, "a player is already trading"
	end
	local trade: Trade = {
		id = id or game:GetService("HttpService"):GenerateGUID(false),
		players = { first, second },
		offers = { [first] = emptyOffer(), [second] = emptyOffer() },
		accepted = { [first] = false, [second] = false },
		state = "open",
		revision = 0,
		expiresAt = os.clock() + lifetimeSeconds,
	}
	openByPlayer[first] = trade
	openByPlayer[second] = trade
	openTrades[trade.id] = trade
	return trade, nil
end

local function cancel(trade: Trade)
	if trade.state == "open" then
		close(trade, "cancelled")
	end
end

-- An expired trade is cancelled the next time anyone touches it, and by the sweep.
local function isLive(trade: Trade): boolean
	if trade.state ~= "open" then
		return false
	end
	if os.clock() > trade.expiresAt then
		cancel(trade)
		return false
	end
	return true
end

-- Call every few seconds from one server loop: cancels abandoned trades and frees their items.
local function sweep()
	for _, trade in openTrades do
		isLive(trade)
	end
end

local function isPositiveWhole(value: number): boolean
	return value == value and value > 0 and value % 1 == 0 and value < 2 ^ 52
end

-- Replaces a player's offer after checking they own everything in it right now.
-- `offer` must already be schema-validated (types) by the network layer.
local function setOffer(trade: Trade, player: Player, offer: Offer, wallet: Ledger.Wallet): (boolean, string?)
	if not isLive(trade) or trade.offers[player] == nil then
		return false, "trade not open for this player"
	end
	for currency, amount in offer.balances do
		if not isPositiveWhole(amount) or (wallet.balances[currency] or 0) < amount then
			return false, "cannot offer that currency amount"
		end
	end
	for kind, count in offer.stacks do
		if not isPositiveWhole(count) or (wallet.stacks[kind] or 0) < count then
			return false, "cannot offer that many"
		end
	end
	local seen: { [string]: boolean } = {}
	for _, itemId in offer.items do
		if wallet.items[itemId] == nil or seen[itemId] then
			return false, "item not owned"
		end
		local holder = lockedItems[itemId]
		if holder ~= nil and holder ~= trade.id then
			return false, "item is in another trade"
		end
		seen[itemId] = true
	end
	-- Swap escrow locks: release the old offer's items, lock the new ones.
	for _, itemId in trade.offers[player].items do
		if lockedItems[itemId] == trade.id then
			lockedItems[itemId] = nil
		end
	end
	for _, itemId in offer.items do
		lockedItems[itemId] = trade.id
	end
	-- A copy: the caller's table could change after this check.
	trade.offers[player] = {
		balances = table.clone(offer.balances),
		stacks = table.clone(offer.stacks),
		items = table.clone(offer.items),
	}
	for participant in trade.accepted do
		trade.accepted[participant] = false -- any change requires both to accept again
	end
	trade.revision += 1
	return true, nil
end

-- Builds one side's ledger change: lose what you offer, gain what the other side offers.
local function changeFor(give: Offer, receive: Offer, receiverItems: { Ledger.ItemRecord }): Ledger.Change
	local balances: { [string]: number } = {}
	for currency, amount in give.balances do
		balances[currency] = (balances[currency] or 0) - amount
	end
	for currency, amount in receive.balances do
		balances[currency] = (balances[currency] or 0) + amount
	end
	local stacks: { [string]: number } = {}
	for kind, count in give.stacks do
		stacks[kind] = (stacks[kind] or 0) - count
	end
	for kind, count in receive.stacks do
		stacks[kind] = (stacks[kind] or 0) + count
	end
	return {
		reason = "trade",
		balances = balances,
		stacks = stacks,
		removeItems = table.clone(give.items),
		addItems = receiverItems,
	}
end

-- Marks acceptance; when both have accepted, commits atomically in memory.
-- `revision` is the one shown on the accepting player's screen. Without it, swapping the offer a
-- moment before the other player clicks makes them accept something they never saw.
-- Returns "waiting", "committed", or a failure reason. The caller then persists (see trading.md).
-- `settle` replaces the plain in-memory commit; pass TradeSave's `stage` for trades that must
-- survive a server crash halfway through saving. It must not yield.
local function accept(
	trade: Trade,
	player: Player,
	revision: number,
	wallets: { [Player]: Ledger.Wallet },
	limits: Ledger.Limits,
	settle: ((id: string, first: Side, second: Side) -> (boolean, string?))?
): string
	if not isLive(trade) or trade.accepted[player] == nil then
		return "trade not open"
	end
	if revision ~= trade.revision then
		return "offer changed"
	end
	trade.accepted[player] = true
	local first, second = trade.players[1], trade.players[2]
	if not (trade.accepted[first] and trade.accepted[second]) then
		return "waiting"
	end
	local firstWallet, secondWallet = wallets[first], wallets[second]
	if not firstWallet or not secondWallet then
		cancel(trade)
		return "player data not loaded"
	end
	local firstOffer, secondOffer = trade.offers[first], trade.offers[second]
	-- Item records travel with ownership; copy them before either side changes.
	local toSecond: { Ledger.ItemRecord } = {}
	for _, itemId in firstOffer.items do
		toSecond[#toSecond + 1] = firstWallet.items[itemId]
	end
	local toFirst: { Ledger.ItemRecord } = {}
	for _, itemId in secondOffer.items do
		toFirst[#toFirst + 1] = secondWallet.items[itemId]
	end
	local firstChange = changeFor(firstOffer, secondOffer, toFirst)
	local secondChange = changeFor(secondOffer, firstOffer, toSecond)
	local ok, reason
	if settle then
		ok, reason = Ledger.validate(firstWallet, firstChange, limits)
		if ok then
			ok, reason = Ledger.validate(secondWallet, secondChange, limits)
		end
		if ok then
			ok, reason = settle(trade.id, { wallet = firstWallet, offer = firstOffer }, { wallet = secondWallet, offer = secondOffer })
		end
	else
		ok, reason = Ledger.applyPair(firstWallet, firstChange, secondWallet, secondChange, trade.id, limits)
	end
	if not ok then
		cancel(trade)
		return reason or "trade failed"
	end
	close(trade, "committed")
	return "committed"
end

-- The player's open trade, for PlayerRemoving and for remote handlers: look the trade up from the
-- sender instead of accepting a trade id from the client.
local function forPlayer(player: Player): Trade?
	return openByPlayer[player]
end

-- Check before selling, dropping, equipping, or crafting with an item.
local function isLocked(itemId: string): boolean
	return lockedItems[itemId] ~= nil
end

-- Call on PlayerRemoving with Trade.forPlayer(player).
local function onPlayerLeft(trade: Trade, player: Player)
	if trade.offers[player] ~= nil then
		cancel(trade)
	end
end

return table.freeze({
	open = open,
	sweep = sweep,
	setOffer = setOffer,
	accept = accept,
	cancel = cancel,
	onPlayerLeft = onPlayerLeft,
	forPlayer = forPlayer,
	isLocked = isLocked,
})
