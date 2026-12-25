---
name: roblox-luau-crossserver
description: Build Roblox systems that span servers and places in Luau - teleports with TeleportAsync and ReservedServerId, party teleports, matchmaking queues on MemoryStore, cross-server locks, MessagingService announcements and events, global queues and leaderboards, and safe data handoff between servers - all idempotent and within platform limits. Use whenever the user mentions teleporting, lobbies, matches, reserved or private servers, parties, matchmaking, cross-server chat or events, global announcements, MemoryStore, MessagingService, or data moving between places. Builds systems; audits go to roblox-luau-reviewer, tests to roblox-luau-testing.
---

# Roblox Luau Cross-Server

Anything that crosses a server boundary can arrive late, twice, or not at all, and a teleport is a moment when two servers touch the same player's data. This skill builds those systems so loss, duplication, and rollback are designed out. Code follows `roblox-luau-programming` rules (`--!strict`, current APIs, server authority, session-locked saves).

## Rules

1. **Messages are hints, never truth.** MessagingService delivery is best effort and not guaranteed. Never grant items or currency from a message alone; a message tells a server to go read authoritative state (DataStore, MemoryStore) or to do something harmless if missed. Every message carries an id; receivers drop ids they have seen.
2. **MemoryStore is expiring coordination, not storage.** Every write has the shortest sensible expiration. Player progress lives in DataStores with session locks; MemoryStore holds queues, presence, locks, and caches that can be rebuilt.
3. **Read-modify-write with `UpdateAsync`,** never Get-then-Set, with backoff on conflicts. Transforms compute only; side effects happen after success.
4. **Teleports hand data over through the session lock.** Save and release the lock on leave (the `PlayerData` pattern in `roblox-luau-programming`); the destination waits for the lock. Teleport data is visible to the client: never put currency, items, or authority in it.
5. **Reserved servers use `ReservedServerId`** (a GUID from `HttpService:GenerateGUID(false)`) on `TeleportOptions`. `ReserveServerAsync`, `ReservedServerAccessCode`, and `ShouldReserveServer` are deprecated. Store the id if more teleports should reach the same server.
6. **Parties travel together:** one `TeleportAsync` call listing every member (`Player.PartyId`, `SocialService:GetPlayersByPartyId`). `TeleportPartyAsync` is deprecated.
7. **Budget against the limits** (`references/limits.md`) and design for the limit, not the average: N servers each publishing to one shared topic costs every server N receives.
8. **Every external call** (`TeleportAsync`, `PublishAsync`, `SubscribeAsync`, MemoryStore) is wrapped in `pcall`, retried only when transient, with backoff.

## Workflow

1. Draw the flow: which server knows what, what crosses the boundary, and what happens if each message or call fails or repeats.
2. Pick the primitive: teleport (`references/teleports.md`), lock or queue or presence on MemoryStore (`references/matchmaking.md`), broadcast on MessagingService (`references/messaging.md`).
3. Build on the assets: `MemoryLock.luau`, `Teleporter.luau`, `Messenger.luau`, `MatchQueue.luau` with `Matchmaker.luau` (queues), `Leaderboard.luau` (global top lists). All are tested on a fake Roblox with failures injected; copy them instead of rewriting them.
4. Compute the budget for the target concurrency and state it.
5. List the failure cases for `roblox-luau-testing`: message lost, message duplicated, teleport fails, player leaves mid-flow, server crashes holding a lock.

## Self-check

- Can a lost message lose value, or a duplicated one create it? (Must be no and no.)
- Any authority in teleport data or messages?
- Every MemoryStore write has an expiration; every lock expires on its own if its server dies.
- Deprecated reserved-server or party APIs?
- Budget computed for peak servers and players, including receives on shared topics?
- Failed teleports retried for transient errors only, with the player told and returned to a safe state?

## References

| Need | Read |
|---|---|
| Exact limits and budget math | `references/limits.md` |
| Teleports, reserved and VIP servers, parties, failures, data handoff | `references/teleports.md` |
| Matchmaking queues, presence, locks on MemoryStore | `references/matchmaking.md` |
| MessagingService patterns, dedupe, sizing | `references/messaging.md` |
| Global leaderboards: all-time, weekly, current amount | `references/leaderboards.md` |
