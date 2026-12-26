# Matchmaking, presence, and locks on MemoryStore

## Ready module

`MatchQueue.luau` (queue, lock, assignments) with `Matchmaker.luau` (who plays whom) implements the shape below without MessagingService: every server polls for its own parties, so nothing depends on a hint arriving.

```lua
--!strict
-- ServerScriptService/Server/Ranked.server.luau (lobby place)
local Players = game:GetService("Players")

local MatchQueue = require(script.Parent.MatchQueue)
local Teleporter = require(script.Parent.Teleporter)

Teleporter.start(function(player: Player, reason: string)
	warn(`{player.Name} could not be teleported: {reason}`) -- put them back in the lobby UI
end)

local parties: { [string]: { Player } } = {}
local ranked = MatchQueue.new({
	name = "Ranked2v2",
	rules = { teams = 2, teamSize = 2, startGap = 100, gapPerSecond = 10, maxGap = 600 },
	passSeconds = 3,
	onMatched = function(partyId: string, assignment: MatchQueue.Assignment)
		const matchPlaceId = 1234567 -- your match place
		local party = parties[partyId]
		parties[partyId] = nil
		if party then
			Teleporter.teleport(matchPlaceId, party, assignment.reservedServerId)
		end
	end,
})

local function queueSolo(player: Player, rating: number)
	local partyId = tostring(player.UserId)
	parties[partyId] = { player }
	if not ranked.join(partyId, { player.UserId }, rating) then
		parties[partyId] = nil
	end
end

Players.PlayerRemoving:Connect(function(player: Player)
	local partyId = tostring(player.UserId)
	parties[partyId] = nil
	ranked.leave(partyId)
end)
game:BindToClose(ranked.stop)

return queueSolo
```

- `rating` and the member list come from server data, never from the client.
- In the match place, `MatchQueue.roster("Ranked2v2")` returns the user ids per team (`roster.teams[1]`), or nil when it is not a match server. Studio Team Test can give the server a different id, so test this part live. A match can start short when someone leaves at the last second; have the match place wait about 30 s and then cancel or fill with bots.
- One sorted map handles a few thousand waiting players. Beyond that, split by region or rating band into several queue names.

## Shape

For a custom queue, keep these properties:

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
