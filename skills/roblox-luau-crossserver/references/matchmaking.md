# Matchmaking, presence, and locks on MemoryStore

## Shape

1. **Queue:** each server writes its queued players into a sorted map shard (`Queue_0..Queue_3`, by user id modulo 4). Key = user id, value = `{ serverId, rating, partyId, joinedAt }`, short expiration (60-120 s). The owning server refreshes entries every 30 s while the player waits; a crashed server's entries expire.
2. **One matchmaker at a time:** every server tries `MemoryLock.acquire("Matchmaker", "lock", 30)` every few seconds; the holder runs matching and calls `renew` before each pass, stopping if renew fails.
3. **Match:** the holder reads the shards (`GetRangeAsync`), forms groups, and for each match generates a `ReservedServerId`, writes an assignment per player to a hash map (`Assignments`, key = user id, value = `{ reservedServerId, placeId }`, expiration 60 s), and removes the players from the queue.
4. **Deliver:** publish a hint on one shared topic (`"MatchFound"`, with the user ids). Each server teleports its own listed players. Because delivery is best effort, each server also checks `Assignments` for its waiting players every few seconds and teleports anyone with an assignment. The assignment, not the message, is the truth.
5. **Arrive:** the match server can read match settings from a hash map keyed by its reserved server id; it never trusts the client for team or rating.

## Rules

- Every MemoryStore write has a short expiration; nothing here is the only copy of anything valuable.
- Removing a matched player from the queue and writing their assignment are separate calls: write the assignment first, then remove. A crash in between leaves a stale queue entry that expires, not a lost player.
- A player who leaves the queue (or the server) is removed by their own server; expiration covers crashes.
- Budget RU: queue refreshes (players x 2/min) + matchmaker reads (shards x passes/min) + assignments. Compute it for peak concurrency.

## Presence ("which server is my friend in")

Write `presence:<userId> = { jobId, placeId }` with a 90 s expiration, refreshed every 60 s while online. Readers treat a missing key as offline. Never use presence for authority.

## Cross-server lock

`assets/MemoryLock.luau`: acquire with a TTL, renew before each unit of work, release when done. The holder must stop as soon as `renew` returns false, because another server may now hold it. Use it for singleton jobs (matchmaker, weekly reset), not for per-player data (that is the DataStore session lock).
