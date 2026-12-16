# Review checklist

Use when reviewing or auditing existing Roblox code. Report findings ranked by the priority order: correctness, security, maintainability, performance. Do not drive-by refactor: match the surrounding style and keep diffs minimal.

## Blockers (fix first)

- [ ] No `--!strict`, or `any` used as a shortcut.
- [ ] Remote handler trusts a client value (damage, price, position, userId, key, table).
- [ ] Remote handler can error on a bad payload, or leaks details back to the client.
- [ ] `InvokeClient`, `loadstring`, or authoritative values read from client-editable places.
- [ ] DataStore: `GetAsync` then `SetAsync`; no session lock; no `loaded` flag; no `BindToClose` save; defaults saved after a failed load.
- [ ] Secrets or server-only logic in ReplicatedStorage or StarterPlayer.
- [ ] Unguarded DataStore, MemoryStore, HTTP, or marketplace call.
- [ ] `ProcessReceipt` not idempotent, or returns `PurchaseGranted` after a failed save.

## Important

- [ ] Deprecated API (see `deprecated-apis.md`).
- [ ] Top-of-file constants block or copied literals.
- [ ] Per-frame allocation (tables, closures, strings, `GetPlayers()`).
- [ ] Polling where an event exists.
- [ ] Connections or threads never cleaned up; player-keyed tables never cleared.
- [ ] Check-then-act across a yield (race).
- [ ] Missing rate limit on a public remote; no violation counter.
- [ ] Network ownership left to the client on important physics.
- [ ] Unbounded or per-change DataStore writes.

## Polish

- [ ] Comments say what, not why. Placeholder names (`data`, `temp`).
- [ ] Nested nil-check pyramids that `if local` would flatten (if status allows).
- [ ] Functions large enough to flag for decomposition.
- [ ] Dead code, commented-out blocks, shipped debug prints.

## Output shape

Findings first, each: location, what breaks, minimal fix. Then one line on what was not verified (not run, traced only).
