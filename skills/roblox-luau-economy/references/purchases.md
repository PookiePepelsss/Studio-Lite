# Shops, receipts, codes, rewards

## Shop (in-game currency)

```lua
--!strict
local HttpService = game:GetService("HttpService")
local ServerStorage = game:GetService("ServerStorage")

local Ledger = require(script.Parent.Ledger)
local Catalog = require(ServerStorage.Catalog) -- server-only prices

local function buy(wallet: Ledger.Wallet, itemKind: string, limits: Ledger.Limits): (boolean, string?)
	local entry = Catalog.shop[itemKind]
	if not entry then
		return false, "not for sale"
	end
	return Ledger.apply(wallet, HttpService:GenerateGUID(false), {
		reason = `shop:{itemKind}`,
		balances = { [entry.currency] = -entry.price },
		addItems = if entry.unique then { Ledger.newItem(itemKind, "shop") } else nil,
		stacks = if entry.unique then nil else { [itemKind] = 1 },
	}, limits)
end

return table.freeze({ buy = buy })
```

The client sends only the item kind (validated with `Schema.oneOf`); the price comes from the server catalog.

## Developer products

Use the `processReceipt` pattern in `roblox-luau-programming` `datastore-and-saving.md`, with `Ledger.apply(wallet, receiptInfo.PurchaseId, change, limits)` as the grant. The purchase id is the transaction id, so a resent receipt is a no-op; return `NotProcessedYet` unless the save that contains the id succeeded. Keep `keepApplied` in the hundreds, so receipt ids outlive any resend.

## Codes and daily rewards

`assets/Rewards.luau`: `claimDaily(wallet, state, ladder, os.time(), limits)` returns the new streak or a reason, `redeemCode(wallet, codes, typed, os.time(), limits)` handles capitals, spaces, expiry, and repeats. Keep `state` (`Rewards.newDaily()`) in the player's record.

- **Anything that may happen only once ever needs `once = true` in its change.** The ledger forgets old transaction ids to keep records small, so a code guarded by the ordinary id can be redeemed again after enough small purchases push it out.
- Days are UTC days from the server's clock. Show the wait with `Rewards.secondsUntilNextDay(os.time())`.
- Rate limit the code remote (burst 3, one per 5 s): short codes can be guessed.
- Global code limits (first 1000 users) need a MemoryStore or DataStore counter updated with `UpdateAsync`: take a slot before granting and give it back if the grant fails.
