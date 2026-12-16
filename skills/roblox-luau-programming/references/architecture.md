# Architecture

Boring, well-understood patterns. One-directional dependencies, no circular ownership. Build for known requirements; flag real future-proofing tension instead of guessing.

## Layout (Rojo)

```
src/
  server/      -> ServerScriptService.Server   (server-only: data, combat rules, secrets-adjacent logic)
  client/      -> StarterPlayer.StarterPlayerScripts.Client
  shared/      -> ReplicatedStorage.Shared     (types, pure helpers, non-secret shared values)
```

`default.project.json` (minimal):

```json
{
  "name": "Game",
  "tree": {
    "$className": "DataModel",
    "ServerScriptService": { "Server": { "$path": "src/server" } },
    "ReplicatedStorage": { "Shared": { "$path": "src/shared" } },
    "StarterPlayer": {
      "StarterPlayerScripts": { "Client": { "$path": "src/client" } }
    }
  }
}
```

Rules:
- Server-only code and any value that must not be read by exploiters never go in `shared/` or `client/`.
- `shared/` has no dependencies on `server/` or `client/`.
- Remotes are created once on the server (or declared in Rojo) under a single `Remotes` folder; the client waits for them.

## Entry points

One Script per side that requires modules and starts them. Modules expose `start()`; they do no work at require time, which keeps load order irrelevant and cycles out.

```lua
--!strict
-- src/server/Main.server.luau
local PlayerData = require(script.Parent.PlayerData)
local Combat = require(script.Parent.Combat)

PlayerData.start()
Combat.start()
```

## Services and ownership

- A service module owns one concern and its state (PlayerData owns saves, Combat owns cooldowns). Other modules ask through its API; they never reach into its tables.
- State keyed by Player is cleared on `PlayerRemoving`.
- Business logic lives in modules, not in remote handlers. Handlers validate, then call a function.
- Data flows server to client by events or replicated state; client to server only as intent.

## Cleanup

Every connection and thread has an owner and a teardown. Minimal pattern:

```lua
--!strict
local Cleanup = {}
Cleanup.__index = Cleanup

export type Cleanup = typeof(setmetatable({} :: { tasks: { RBXScriptConnection | thread | () -> () } }, Cleanup))

function Cleanup.new(): Cleanup
	return setmetatable({ tasks = {} }, Cleanup)
end

function Cleanup.add(self: Cleanup, item: RBXScriptConnection | thread | () -> ())
	self.tasks[#self.tasks + 1] = item
end

function Cleanup.destroy(self: Cleanup)
	for _, item in self.tasks do
		if typeof(item) == "RBXScriptConnection" then
			item:Disconnect()
		elseif type(item) == "thread" then
			task.cancel(item)
		else
			item()
		end
	end
	table.clear(self.tasks)
end

return table.freeze(Cleanup)
```

Use a maintained library (Janitor, Trove) when dependencies are allowed.

## Tooling

Match the repo's existing Rojo, Wally, StyLua (`stylua.toml`), and Selene (`selene.toml`, `std = "roblox"`) configs. Add a Wally package only with justification and never bump versions as a side effect; do not reformat unrelated files; fix lint warnings only in code you touch. Keep strict mode on in luau-lsp/Studio so the errors you see match what ships.

## Data and failure modes

Think through data flow, ownership, and failure before coding. Non-critical failures degrade gracefully; critical ones (save/load) fail closed. See `networking-security.md` for timeouts and retries.
