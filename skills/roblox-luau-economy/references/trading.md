# Trading

## In-server protocol (`assets/Trade.luau`)

1. Server opens a trade between two loaded players on the same server with a lifetime (`Trade.open(a, b, 120)`). A player can be in one open trade at a time, so the same coins cannot be offered twice. Never cross-server trades without the protocol below.
2. Each side sets an offer through a validated remote; the server checks ownership now and locks offered items in escrow (an item can be in one open trade).
3. Any offer change clears both acceptances and raises `trade.revision`. Send the revision with every offer update, and have the client send back the one it is showing: `Trade.accept(trade, player, revision, wallets, limits)` refuses a stale one. Clearing acceptances alone is not enough: a scammer swaps the offer just before the victim clicks, and the click then lands on the new offer. Also disable the accept button for about 3 s after a change (UX only).
4. On the second accept, the server re-validates both wallets and applies both sides with `Ledger.applyPair` in one block with no yield.
5. Wire it from the sender, not from ids the client sends: `Trade.forPlayer(player)` finds the open trade, for the offer and accept remotes and for `PlayerRemoving`. Other systems check `Trade.isLocked(itemId)` before they sell, drop, or craft an item.
6. Leaving, disconnecting, a failed re-validation, or the lifetime running out cancels and releases locks. Call `Trade.sweep()` every few seconds from one server loop so abandoned trades free their items even if nobody touches them again.

## Persisting a committed trade

DataStores have no multi-key transactions, so two players' records cannot be written atomically. Pick by the value at stake:

**Standard (most games).** Both records live in session-locked memory, so the commit is already consistent in memory. Mark both sessions dirty and save both immediately in parallel. The only gap is a server crash between the two writes (milliseconds). Record the trade id in both records (`applied`) and in an audit log, so a half-saved trade is detectable (one record has the id, the other does not) and fixable by an admin tool.

**High value (limited items, real-money markets): `assets/TradeSave.luau`.**

1. `Trade.accept(..., limits, tradeSave.stage)`: in one step with no yield, the offered things leave both wallets and become a pending entry in each. They are now in neither inventory, so they cannot be spent, sold, or offered again.
2. `tradeSave.finish(trade.id, a, b)` saves both records, then writes one decision to a journal store. That single write is the moment the trade happens. Any failed save makes the decision "aborted".
3. Each side settles its pending entry by the decision (gain or refund) and is saved again.
4. On load, before the player can act, `tradeSave.resolve(wallet)` settles whatever a crash left behind.

When a load finds no decision, it must **write** "aborted", not just drop the entry. Otherwise a slow first server can still commit afterwards: one side was refunded, the other also receives the item. The random-crash test reproduces exactly that dupe when the write is removed.

```lua
--!strict
-- ServerScriptService/Server/Trading.luau
local DataStoreService = game:GetService("DataStoreService")
local Ledger = require(script.Parent.Ledger)
local PlayerData = require(script.Parent.PlayerData)
local Trade = require(script.Parent.Trade)
local TradeSave = require(script.Parent.TradeSave)

local limits: Ledger.Limits = { maxBalance = 1e9, maxStack = 9999, keepApplied = 300, keepRecent = 50 }
local tradeSave = TradeSave.new({
	journal = DataStoreService:GetDataStore("TradeJournal_v1"),
	attempts = 4,
	wait = function(seconds: number)
		task.wait(seconds)
	end,
	keepApplied = limits.keepApplied,
	keepRecent = limits.keepRecent,
})

local function onAccept(player: Player, revision: number, wallets: { [Player]: Ledger.Wallet })
	local trade = Trade.forPlayer(player)
	if not trade or Trade.accept(trade, player, revision, wallets, limits, tradeSave.stage) ~= "committed" then
		return
	end
	local a, b = trade.players[1], trade.players[2]
	local function party(owner: Player): TradeSave.Party
		return { wallet = wallets[owner], save = function(): boolean
			return PlayerData.saveNow(owner)
		end }
	end
	local result = tradeSave.finish(trade.id, party(a), party(b)) -- yields: show "saving" until it returns
	if result == "unknown" then
		warn(`[Trading] {trade.id} is not settled; both players get the outcome on their next load`)
	end
end

return table.freeze({ onAccept = onAccept, resolve = tradeSave.resolve })
```

It costs four saves and one journal write per trade. The wallets passed in must be the live tables inside each player's saved data, not copies. Journal entries are small and must stay: a player may load a pending trade months later.

**One-way gifts** (no exchange): save the giver's removal before the receiver's gain. A crash between them loses the item (recoverable from the audit log) instead of duplicating it.

## Failure cases to test (hand to `roblox-luau-testing`)

- Offer an item, then trade it in a second trade: second offer rejected.
- Offer, the other side accepts, change offer: acceptances reset.
- Accept with an old revision after the other side changed their offer: refused, nothing changes.
- Leave between accepts: trade cancelled, locks released.
- Item removed by another transaction after it was offered: commit re-validation fails, nothing changes.
- Same trade id applied twice: duplicate, no change.
- Open a second trade while one is open: refused.
- Let a trade expire: items are unlocked and can be offered elsewhere.
- Crash at every persistence step, failed saves, lost answers, and a frozen server that wakes up late: totals across both players unchanged (`tests/TradeSave.spec.luau`).
