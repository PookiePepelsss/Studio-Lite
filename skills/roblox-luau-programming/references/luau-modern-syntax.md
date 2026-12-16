# Modern Luau syntax

Contents: strict typing patterns · conditional bindings · const · export · cyclic requires.
Status of each feature: `beta-features.md`. Every new-feature example shows old next to new.

## Strict typing patterns

```lua
--!strict
type Result<T> = { ok: true, value: T } | { ok: false, reason: string }

local function parseCount(raw: unknown): Result<number>
	if type(raw) ~= "number" or raw ~= raw then
		return { ok = false, reason = "not a number" }
	end
	return { ok = true, value = math.clamp(math.floor(raw), 0, 99) }
end
```

- Prefer `unknown` over `any` for untrusted input (remote arguments), then refine with `typeof`/`type`.
- Cast instances once at the boundary: `local remote = ReplicatedStorage.Remotes.Attack :: RemoteEvent`.
- Use string-literal unions instead of loose strings: `type Slot = "head" | "torso"`.
- Module surfaces: `export type` for types, annotate every exported function.

## Conditional bindings: `if local`, `if const`, `while local`, `while const`

One name, one value. Scoped to the guarded block. Narrows `T?` to `T`. Fresh binding per loop iteration. No multi-return, no compound conditions.

Old:

```lua
-- OLD (shown for contrast, do not write)
local character = player.Character
if character then
	local humanoid = character:FindFirstChildWhichIsA("Humanoid")
	if humanoid then
		local rootPart = humanoid.RootPart
		if rootPart then
			rootPart.Anchored = false
		end
	end
end
```

New (guard clauses stay preferred when they read better; use bindings to remove the pyramid):

```lua
--!strict
if local character = player.Character then
	if local humanoid = character:FindFirstChildWhichIsA("Humanoid") then
		if local rootPart = humanoid.RootPart then
			rootPart.Anchored = false
		end
	end
end
```

`while local` replaces the break-on-nil loop.

Old:

```lua
-- OLD (shown for contrast, do not write)
while true do
	local job = queue:pop()
	if not job then
		break
	end
	job:run()
end
```

New:

```lua
--!strict
while local job = queue:pop() do
	job:run()
end
```

Not allowed, so keep the stable shape:

```lua
-- OLD (shown for contrast, do not write)
-- if local ok, result = pcall(f) then  -- invalid: two names
local ok, result = pcall(f)
if ok then
	-- use result
end
```

## `const`

Old:

```lua
-- OLD (shown for contrast, do not write)
local function retry()
	local maxRetries = 3 -- can be reassigned by mistake
end
```

New:

```lua
--!strict
local function retry()
	const maxRetries = 3
end
```

If the target Studio rejects `const`, use `local` and say so.

## `export` (Studio beta: Luau Modularity)

Old (stable):

```lua
--!strict
-- OLD (shown for contrast, do not write)
local Inventory = {}

export type Slot = { id: string, count: number }

function Inventory.count(slots: { Slot }): number
	return #slots
end

return table.freeze(Inventory)
```

New (beta; no top-level `return` allowed, exported tables freeze after load):

```lua
--!strict
-- beta: Luau Modularity
export type Slot = { id: string, count: number }

export function count(slots: { Slot }): number
	return #slots
end
```

## Cyclic requires (same beta)

Scenario: `Inventory` holds `Item`s, `Item` calls back into its `Inventory`.

Old (stable): break the cycle with a lazy require inside the function, and share types through a third module.

```lua
--!strict
-- OLD (shown for contrast, do not write)
-- Item.luau
local Types = require(script.Parent.Types)

local Item = {}

function Item.discard(item: Types.Item)
	-- Inventory is required here, after both modules finished loading
	local Inventory = require(script.Parent.Inventory)
	Inventory.remove(item.owner, item)
end

return table.freeze(Item)
```

New (beta; every module in the cycle uses `export`; touch the other module only inside functions):

```lua
--!strict
-- beta: Luau Modularity + cyclic requires
-- Item.luau
local Inventory = require(script.Parent.Inventory)

export type Item = { id: string, owner: Inventory.Inventory? }

export function discard(item: Item)
	if local owner = item.owner then
		Inventory.remove(owner, item)
	end
end
```

```lua
--!strict
-- beta: Luau Modularity + cyclic requires
-- Inventory.luau
local Item = require(script.Parent.Item)

export type Inventory = { items: { Item.Item } }

export function remove(inventory: Inventory, item: Item.Item)
	local index = table.find(inventory.items, item)
	if index then
		table.remove(inventory.items, index)
	end
end
```

Never call into the other module at load time; the cycle is only safe after initialization. This sample also uses `if local`, so it depends on that feature's status too.
