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

**High value (limited items, real-money markets): two-phase commit.**

1. `UpdateAsync` each player's record to add `pendingTrades[tradeId] = { change, partnerId }`.
2. Write a journal key `Trade_<tradeId>` with `{ state = "committed" }` via `UpdateAsync`. This write is the commit point.
3. Apply both changes in memory (`Ledger.applyPair`) and save both records, removing the pending entry.
4. On every load: for each `pendingTrades` entry not in `applied`, read `Trade_<id>`. Committed: apply the stored change with `Ledger.apply` (idempotent by id). Missing: drop the pending entry (the trade never committed).

Every step is idempotent, so a crash at any point resolves to "both sides" or "neither side". It costs about five writes per trade; budget accordingly.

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
- Crash simulation at each persistence step (two-phase): totals across both players unchanged.
