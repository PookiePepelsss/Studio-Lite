# Remote registry

## Declaring remotes (server)

```lua
--!strict
-- ServerScriptService/Server/Network.server.luau
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local ServerScriptService = game:GetService("ServerScriptService")

local Net = require(ReplicatedStorage.Shared.Net)
local Schema = require(ReplicatedStorage.Shared.Schema)
local Violations = require(ServerScriptService.Server.Violations)
local Combat = require(ServerScriptService.Server.Combat)
local Shop = require(ServerScriptService.Server.Shop)

Net.serve({
	{ name = "Attack", validate = Schema.args(Schema.instance("Model")), burst = 3, perSecond = 2 },
	{ name = "BuyItem", validate = Schema.args(Schema.oneOf({ "Sword", "Shield", "Potion" })), burst = 2, perSecond = 1 },
	{ name = "Aim", unreliable = true, validate = Schema.args(Schema.vector3(10000)), burst = 30, perSecond = 30 },
	{ name = "StateDelta", validate = Schema.args(), burst = 0, perSecond = 0 }, -- server-to-client only: no Net.on
}, function(player, remoteName, reason)
	Violations.flag(player, `{remoteName}: {reason}`)
end)

Net.on("Attack", Combat.onAttack)
Net.on("BuyItem", Shop.onBuy)
Net.on("Aim", Combat.onAim)
```

Rules:
- `Net`, `Schema`, and `Replicator` live in `ReplicatedStorage.Shared` (the client needs `Net.remote`); handlers, prices, and violations stay in `ServerScriptService`.
- A server-to-client-only remote gets `burst = 0` and no `Net.on`; client fires reach no handler. To count them as violations, add `Net.on(name, function() end)`: the schema and zero burst reject every call first.
- Rate limits are per player, per remote. Size them to legitimate play plus a margin; log violations for a week before tightening.
- Handlers receive values the schema already proved; they still apply game rules (cooldown, ownership, distance, cost) from server state.

## Handler shape

```lua
--!strict
local Combat = {}

function Combat.onAttack(player: Player, target: Model)
	-- schema guaranteed: target is a Model still in the game. Game rules only from here.
end

return table.freeze(Combat)
```

## Client

```lua
--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Net = require(ReplicatedStorage.Shared.Net)

local attack = Net.remote("Attack") :: RemoteEvent
local stateDelta = Net.remote("StateDelta") :: RemoteEvent

stateDelta.OnClientEvent:Connect(function(changes: { [string]: any })
	-- apply to local view state; never trust it for anything that matters on the server
end)

local function requestAttack(target: Model)
	attack:FireServer(target)
end
```

## Server RemoteFunctions

Avoid them unless a reply is essential (inventory fetch on open). Same validation and rate limit; return only what the player may see; never `InvokeClient`. A request-reply over two RemoteEvents with a request id is often simpler and cannot hang the server.

## Migration from scattered remotes

1. List every `RemoteEvent`/`RemoteFunction` and its handlers (the reviewer's scanner finds `OnServerEvent`).
2. Declare each in `Net.serve` with the schema its handler actually needs.
3. Move handler bodies to `Net.on`; delete their manual type checks only after the schema covers them.
4. Delete the old instances; search the client for `WaitForChild` on old names.
