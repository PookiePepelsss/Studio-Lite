# Schema design

```lua
--!strict
export type PlayerRecord = {
	schemaVersion: number,
	wallet: {
		balances: { [string]: number }, -- "Coins", "Gems"
		stacks: { [string]: number }, -- "Potion" -> 12
		items: { [string]: { id: string, kind: string, createdAt: number, origin: string } },
		applied: { [string]: number },
		appliedOrder: { string }, -- applied ids oldest first; older records get it rebuilt on load
		recent: { { id: string, at: number, reason: string } },
		claims: { [string]: number }?, -- once-ever ids: codes, starter packs
		pendingTrades: { [string]: any }?, -- trades caught by a crash, settled on load (TradeSave)
	},
	daily: { lastDay: number, streak: number },
	stats: { [string]: number },
}
```

Rules:
- **Stackable vs unique.** If two copies are interchangeable, store a count. If a copy can differ (level, enchant, serial, tradable history), it is a unique record with a GUID.
- **Integers only for currency.** No fractions; cap at a sane maximum well below 2^53.
- **Catalog on the server.** Prices, rewards, recipes, drop tables live in a ServerStorage module. The record stores kinds and counts, not prices.
- **No derived values in the record** (level from XP, total power): compute them.
- **Version and migrate** with the `datastore-and-saving.md` pattern in `roblox-luau-programming`; never drop unknown fields.
- **Size.** Uniques grow without bound in collector games: cap inventory slots, or archive old items under a second key, and keep the record well under the DataStore value limit.

## Views

Leaderstats, GUI, and Tools are built from the record after every ledger change (fire a `changed` signal from the session module). They are never read back. A Tool in Backpack is a picture of an item, not the item.
