# DataStores, saving and loading

Contents: record shape · flow · the module · wiring · receipts · migrations · budgets · ProfileStore.

## Rules

The eleven always-on DataStore rules are in `SKILL.md`; the module below implements all of them.

## Record shape

```
{ data = { schemaVersion, coins, inventory, receipts, ...unknown fields kept }, lock = { token, time } | nil }
```

## Flow

Join: reserve session slot before any yield, `UpdateAsync` to take the lock (wait and retry while another server holds a fresh lock), migrate, reconcile, validate, set `loaded`, start autosave. Leave: cancel autosave, final write with lock release. Shutdown: release every session in parallel, wait for all (bounded under the 30 s limit).

## The module

Copy `assets/SessionStore.luau` (locking and safe writes, unit-tested) and `assets/PlayerData.luau` (Roblox wiring) into one ServerScriptService folder, then edit the marked parts of `PlayerData`: the type and `newTemplate`, `migrations`, `isValid`. Do not rewrite the locking from memory; these are the details people get wrong:

| Detail | What breaks without it |
|---|---|
| The lock token is unique per **session**, not `game.JobId` | A player who leaves and rejoins the same server loads the pre-save record while the old save is in flight: rollback, and a dupe if they traded |
| A save requires **our** token; a missing lock also refuses | Our lock expires, another server loads, saves, and leaves (lock cleared); our late save then overwrites newer data |
| Losing the lock kicks the player | They keep playing and trading on data that can never be saved |
| Flags are reset inside the transform | Roblox may run a transform more than once; stale flags report the wrong outcome |
| The slot is reserved before the first yield | Two loads race for one player |
| Leaving during the load unlocks | The player is locked out for five minutes |
| Shutdown waits for saves that leaving players already started, not only for current players | The last player's leaving closes the server: they are gone from the player list, so a loop over it saves nobody and the save in flight is cut off |
| Every write passes the user id as `UpdateAsync`'s second result | Roblox cannot match a deletion request to the record; a write without it clears the tag |

```lua
--!strict
-- ServerScriptService/Server/Main.server.luau
local PlayerData = require(script.Parent.PlayerData)

PlayerData.loaded:Connect(function(player: Player)
	local data = PlayerData.get(player)
	if data then
		-- build leaderstats and UI state from data here
	end
end)
PlayerData.start() -- after connecting, or players already in the server are missed
```

`loaded` passes only the player on purpose: BindableEvents and remotes copy tables, so a table sent through one is a copy, and changes to it are never saved.

## Moving from an older save system

```lua
--!strict
local DataStoreService = game:GetService("DataStoreService")
local PlayerData = require(script.Parent.PlayerData)

local oldStore = DataStoreService:GetDataStore("OldSaves") -- read only: never write or delete here

PlayerData.start({
	importLegacy = function(userId: number): { [string]: any }?
		local saved = oldStore:GetAsync(tostring(userId)) -- no pcall: an error must reach PlayerData
		return if saved then { schemaVersion = 1, gold = saved.Gold, inventory = saved.Items } else nil
	end,
})
```

It runs once per player, under the session lock, only while they have no new record. If the old store cannot be read, the player is asked to rejoin instead of getting an empty save that would then replace their progress. Close the old servers before players reach the new ones, or progress made there afterwards is not imported.

## Wiring a developer product

```lua
--!strict
-- ServerScriptService/Server/Shop.server.luau
local MarketplaceService = game:GetService("MarketplaceService")
local PlayerData = require(script.Parent.PlayerData)

MarketplaceService.ProcessReceipt = function(info)
	return PlayerData.processReceipt(info, function(_player, data, productId)
		-- The product catalog lives server-side; the client never names a price or reward.
		if productId == 1234567 then
			data.coins += 500
			return true
		end
		return false
	end)
end
```

Replace the placeholder ProductId with the real one from the developer dashboard. Never accept a product id or amount from a remote.

## Notes and trade-offs

- **Autosave and leaving:** leaving waits for a save already in flight, then cancels the autosave thread and does the final write, so writes never interleave.
- **Receipt growth:** `receipts` grows with purchases. Prune very old ids on schema migrations only if you accept that Roblox may, in rare cases, resend an old unprocessed receipt.
- **Lock expiry:** 300 s must comfortably exceed the longest gap between lock refreshes (autosave every 120-150 s plus retry time). Each autosave refreshes the lock time, so a live server never looks stale; a crashed server's lock expires after five minutes, which is the worst-case wait for that player.
- **Corrupt data on load:** the module kicks and unlocks without writing. Do not auto-repair what you cannot explain.
- **Tested:** `SessionStore` is unit-tested against an in-memory store (two servers, same-server rejoin, expiry, failures, repeated transforms). `PlayerData` is tested end to end on a fake Roblox server (join, rejoin, autosave, takeover, lost responses, purchases, shutdown with a save in flight). Still confirm your edited copy once in a live test server: real limits and latency are not simulated.
- **Upgrading from a `jobId` lock** (earlier versions of this skill): old locks simply expire after five minutes. Shut down old servers when you deploy, so both versions do not run together.

## Migrations

Add a function at `migrations[n]` that upgrades `n` to `n + 1`; `latestVersion()` follows automatically. Migrations mutate in place, are idempotent on partial data, and never delete unknown fields. Data from a newer version than the server knows is refused, never downgraded, which protects rollouts where old and new servers overlap.

## Budgets

Requests are throttled per key and per server. Do not loop writes, do not save on every change, stagger autosaves, and keep each record small (the hard limit is about 4 MB; stay far below). For large or growing data, split into several keys or compress with `buffer`/serialization. For global lists use OrderedDataStore or MemoryStore, each wrapped like above.

## ProfileStore

When the user allows dependencies, prefer ProfileStore (successor to ProfileService): it implements session locking, reconcile, release, and shutdown handling with community testing. Search its current docs for the API before writing code. Keep all rules above: loaded checks, kick on failure, receipts idempotent.
