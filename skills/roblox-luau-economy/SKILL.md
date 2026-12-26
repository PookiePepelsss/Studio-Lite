---
name: roblox-luau-economy
description: Design and build dupe-proof Roblox economies and player data in Luau - currency and inventory schemas with unique item ids, an atomic idempotent ledger for every balance change, server-side trades with escrow and safe save ordering, shops and developer-product receipts, data migrations, and audit logs that trace a dupe after it happens. Use whenever the user builds or redesigns currency, inventory, items, trading, gifting, crafting, shops, rewards, daily claims, or player data schemas, or asks how to stop item or currency duplication at the design level. Builds systems; audits go to roblox-luau-reviewer, tests to roblox-luau-testing.
---

# Roblox Luau Economy

Most dupes are design bugs: two sources of truth, a balance change split across a yield, or two saves that must both happen. This skill designs the data so those cannot occur, then builds it with `roblox-luau-programming` rules (`--!strict`, current APIs, server authority, session-locked saves via its `datastore-and-saving.md`).

## Five rules

1. **One source of truth.** Each player's balances and items live in one server-side record loaded with a session lock. Tools, GUIs, leaderstats, and Backpack contents are views built from it, never read back as truth.
2. **Every change is one ledger transaction.** All balance and item changes go through `Ledger.apply(record, transactionId, change)`: validated in full first, then applied in one synchronous block with no yield, recorded by id so a retry is a no-op.
3. **Items that matter have unique ids** (GUIDs). Ownership moves; items are never copied. Stackables (potions) are counts; uniques (a named sword) are records.
4. **Cross-player moves use escrow and a safe save order.** Trades lock items, apply both sides atomically in memory, then save both records at once. One-way gifts save the giver's removal before the receiver's gain, so a crash in between loses an item (recoverable from the journal) instead of duplicating it.
5. **Every grant leaves a trace.** The ledger keeps a bounded recent-transactions list per player; a global audit log (OrderedDataStore or an external sink) records high-value moves so a dupe can be traced and reversed.

## Workflow

1. Write the schema (`references/schema-design.md`): currencies, stackables, uniques, limits, version field.
2. List every source and sink of value (rewards, shop, trades, crafting, codes, purchases, admin grants). Each becomes a named transaction type with server-owned amounts.
3. Build on `assets/Ledger.luau`; wire sources and sinks to it. Prices and rewards come from server-side tables, never from a remote.
4. Trades: `assets/Trade.luau` state machine (`references/trading.md`).
5. Purchases: `ProcessReceipt` calls the ledger with `PurchaseId` as the transaction id, in the same record write (`references/purchases.md`).
6. Add invariants and audits (`references/auditing.md`) and hand them to `roblox-luau-testing` as tests.

## Self-check

- Any place that changes balances or items outside `Ledger.apply`?
- Any yield between reading a balance and changing it?
- Any value derived from instances, Attributes, leaderstats, or client input?
- Unique items have GUIDs; no path creates a second record with the same id.
- Trades lock items in escrow and re-validate at commit; gifts save the giver first.
- Selling, dropping, equipping, and crafting refuse items where `Trade.isLocked(id)`.
- `PlayerRemoving` cancels `Trade.forPlayer(player)`; trade remotes look the trade up from the sender and never take a trade id.
- Once-ever grants (codes, starter packs) set `once = true`; wallets with `pendingTrades` are resolved on load.
- Receipts and codes are idempotent by id; daily rewards write the claim before granting.
- Server-side tables for every price, reward, and recipe.

## References

| Need | Read |
|---|---|
| Record shape, stackables vs uniques, limits, versioning | `references/schema-design.md` |
| Trade protocol and failure cases | `references/trading.md` |
| Shops, developer products, codes, daily rewards | `references/purchases.md` |
| Invariants, audit logs, dupe detection and rollback | `references/auditing.md` |

Assets: `Ledger.luau` (every change), `Trade.luau` (offers and accepts), `TradeSave.luau` (crash-safe saving of valuable trades), `Rewards.luau` (daily streaks, codes).
