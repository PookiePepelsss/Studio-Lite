# Where fixed values go

Rule: no constants block at the top of a script. Each value lives where it is used, at the narrowest scope that keeps it readable.

## Decision table

| Situation | Put it | Example |
|---|---|---|
| Meaning is obvious from the call | Inline literal | `task.wait(0.5)`, `math.clamp(hp, 0, 100)`, `table.create(64, false)` |
| Needs a name to be understood | Function-scoped `const` | `const maxRetries = 3` inside the function that retries |
| Used by several scripts | One small shared module | `export const` (beta) or frozen table (stable) |
| Designer or caller may tune it | Parameter or Attribute | `function spawnWave(options: SpawnOptions)`, `model:GetAttribute("Cooldown")` (server reads only server-owned instances) |
| One of a closed set | String-literal union type | `type Rarity = "common" | "rare" | "epic"` |

Attributes are tunables only when the server owns the instance. A value a client can edit is never authoritative.

## Before and after

```lua
--!strict
-- BAD: constants block at the top
local MAX_RETRIES = 3
local RETRY_DELAY = 2
local SPAWN_RADIUS = 40
local MAX_ENEMIES = 25
```

```lua
--!strict
-- GOOD: each value where it is used
local function fetchWithRetry<T>(operation: () -> T): T?
	const maxRetries = 3
	for attempt = 1, maxRetries do
		local ok, result = pcall(operation)
		if ok then
			return result
		end
		task.wait(2 ^ attempt)
	end
	return nil
end
```

Tunables as parameters:

```lua
--!strict
export type SpawnOptions = {
	radius: number,
	maxAlive: number,
}

local function spawnWave(origin: Vector3, options: SpawnOptions)
	-- caller decides the numbers; this file has none to scroll past
end
```

## Shared values

Stable form (works without any beta):

```lua
--!strict
-- ReplicatedStorage/Shared/Limits.luau
return table.freeze({
	maxInventorySlots = 40,
	maxStackSize = 99,
})
```

Beta form (Luau Modularity): replace the table with `export const maxInventorySlots = 40` lines. Do not combine with a top-level `return`. State the beta dependency in the reply.

Server-only shared values (drop rates, prices) go in a module under ServerStorage or ServerScriptService, never ReplicatedStorage.

Service caches (`local Players = game:GetService("Players")`), instance caches, and type declarations are not fixed values. Two or more column-0 literal locals, a file-level config table, or one literal copied into several scripts are.
