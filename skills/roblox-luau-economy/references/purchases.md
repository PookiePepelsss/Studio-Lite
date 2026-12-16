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

Use the `processReceipt` pattern in `roblox-luau-programming` `datastore-and-saving.md`, with `Ledger.apply(wallet, receiptInfo.PurchaseId, change, limits)` as the grant. The purchase id is the transaction id, so a resent receipt is a no-op; return `NotProcessedYet` unless the save that contains the id succeeded. Keep `keepApplied` large enough that receipt ids are remembered well beyond any resend window.

## Codes and daily rewards

- Write the claim (`claims["code:SUMMER"] = os.time()`) and the reward in one `Ledger.apply` call with the claim key as the transaction id (`"code:SUMMER"`, `"daily:" .. dayNumber`). A double-fire then finds the id already applied.
- Day boundaries from `os.time()` in UTC on the server; never from the client clock.
- Global code limits (first 1000 users) need a MemoryStore or DataStore counter updated with `UpdateAsync`; decrement before granting and refund on grant failure.
