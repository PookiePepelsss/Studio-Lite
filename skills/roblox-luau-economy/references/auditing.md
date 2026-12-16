# Invariants, audits, dupe response

## Invariants (turn each into a test with roblox-luau-testing)

- Balances and stack counts are non-negative integers below their caps.
- Every unique item id exists in exactly one player record (or one escrow, or one archive).
- Total currency changes only through transactions with a known reason; `sum(sources) - sum(sinks)` matches the change in total supply.
- Every applied transaction id is unique per player.

## Audit log

- Per player: the ledger's bounded `recent` list (cheap, travels with the record).
- Global, for high-value events (trades, rare drops, purchases, admin grants): append `{ txId, userIds, reason, items, amounts, time }` to a separate store. Batch writes; never write per minor change. For large games, send to an external service through `HttpService` with a key from the Secrets store.

## Detecting dupes

- **Unique id collision:** when loading a record, check each item id against a MemoryStore set or a periodic offline scan; the same id in two records means a dupe.
- **Supply drift:** track total currency per kind from transactions; alert when supply grows faster than its sources explain.
- **Half-applied trades:** a trade id in one partner's `applied` but not the other's.

## Responding

1. Fix the cause first (the reviewer and testing skills).
2. Use audit entries to find affected accounts; reverse with admin transactions that have their own ids and reasons, never by editing records by hand.
3. Do not ban from a single signal; review the trail.
