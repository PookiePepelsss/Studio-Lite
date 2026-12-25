# Teleports

## Public, specific, reserved, VIP

| Goal | `TeleportOptions` |
|---|---|
| Any public server of a place | none |
| A specific public server | `ServerInstanceId = jobId` |
| A developer-created private server (match, dungeon, party lobby) | `ReservedServerId = HttpService:GenerateGUID(false)`; the first teleport creates it, the same id reaches it again |
| A player-purchased VIP server | `VipServerId = privateServerId` |

`ReserveServerAsync`, `ReservedServerAccessCode`, and `ShouldReserveServer` are deprecated: `ReserveServerAsync` only generated a GUID. To migrate, generate the GUID yourself, store it where later teleports need it (a DataStore or MemoryStore key per session), and set `ReservedServerId`. Existing access-code servers keep working.

## Group and party teleports

```lua
--!strict
local Players = game:GetService("Players")
local SocialService = game:GetService("SocialService")
local Teleporter = require(script.Parent.Teleporter)

-- Sends a player and their party members in this server to one new reserved server.
local function sendPartyToMatch(leader: Player, matchPlaceId: number)
	local group = { leader }
	local partyId = leader.PartyId
	if partyId ~= "" then
		local ok, members = pcall(SocialService.GetPlayersByPartyId, SocialService, partyId)
		if ok then
			group = members
		end
	end
	local present: { Player } = {}
	for _, member in group do
		if member.Parent == Players then
			present[#present + 1] = member
		end
	end
	Teleporter.teleport(matchPlaceId, present, Teleporter.newReservedServerId())
end

return table.freeze({ sendPartyToMatch = sendPartyToMatch })
```

Read `PartyId` on the server only (`""` outside a party). Members in other servers need `SocialService:GetPartyAsync` (pcall) and a cross-server message telling their server to teleport them to the same `ReservedServerId`. Verify the Party API against current docs before building on it.

## Data across a teleport

1. Before teleporting, the player's data is saved and its session lock released (the `PlayerData` module does this on `PlayerRemoving`, which fires as they leave).
2. The destination loads with the same session lock and waits or retries while the old server still holds it.
3. Teleport data (`SetTeleportData`, read with `Player:GetJoinData`) is visible to the client and forgeable. Use it only for harmless hints (spawn point, chosen map) and validate it; never for currency, items, or permissions.
4. For larger non-authoritative handoff (match settings, team assignments), write to a MemoryStore hash map under the reserved server id with a short expiration, and have the destination read it.

## Failures

`Teleporter` retries transient failures with backoff (the whole group together when the call itself fails, one player when only theirs did) and calls your give-up handler for the rest: return the player to a safe state (lobby UI, refund an entry fee through the ledger with an idempotent id) and tell them. Never charge for a match until the player has arrived; charge on the destination server.
