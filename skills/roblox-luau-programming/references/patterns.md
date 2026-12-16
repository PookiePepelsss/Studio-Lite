# Optimized system patterns

Contents: object pool · budgeted frame work · reused query params · tag-driven systems · batched replication · prediction with authority. Read when building spawners, projectiles, AI, queues, or per-frame systems. Measure before adopting; a pattern here is a starting shape, not a mandate.

## Object pool (spawners, projectiles, effects)

Reuse instances instead of creating and destroying them. Creation cost moves to startup, and nothing is garbage per spawn.

```lua
--!strict
export type Pool<T> = {
	acquire: () -> T,
	release: (item: T) -> (),
}

local function create<T>(build: () -> T, reset: (item: T) -> ()): Pool<T>
	local free: { T } = {}
	return {
		acquire = function(): T
			local count = #free
			if count == 0 then
				return build()
			end
			local item = free[count]
			free[count] = nil
			return item
		end,
		release = function(item: T)
			reset(item) -- park it: Parent = nil, Anchored, stop emitters, clear state
			free[#free + 1] = item
		end,
	}
end

return table.freeze({ new = create })
```

Cap the pool where memory matters (`Destroy` extras on release). A pooled item must be fully reset: a stale connection or attribute from the last use is the usual bug.

## Budgeted frame work (large queues without frame spikes)

Process a persistent queue under a time budget each frame. The queue and handler are built once, so the loop allocates nothing.

```lua
--!strict
local function drain<T>(queue: { T }, handle: (item: T) -> (), budgetSeconds: number)
	local deadline = os.clock() + budgetSeconds
	while os.clock() < deadline do
		local item = table.remove(queue) -- LIFO; use a head index when order matters
		if item == nil then
			return
		end
		handle(item)
	end
end

return table.freeze({ drain = drain })
```

Call it from one `Heartbeat` connection with a budget well under a frame (for example `0.002`). Never yield inside `handle`.

## Reused query params (raycasts and spatial queries)

`RaycastParams` and `OverlapParams` are objects; building them per call allocates. Build once, change only what must change.

```lua
--!strict
local enemies = workspace:WaitForChild("Enemies", 10)

local overlap = OverlapParams.new()
overlap.FilterType = Enum.RaycastFilterType.Include
overlap.MaxParts = 32
if enemies then
	overlap.FilterDescendantsInstances = { enemies } -- set once, not per query
end

local function partsNear(position: Vector3, radius: number): { BasePart }
	return workspace:GetPartBoundsInRadius(position, radius, overlap)
end

return table.freeze({ partsNear = partsNear })
```

The returned array is a new table per call: keep this off per-frame paths, or query on a timer and cache. Prefer spatial queries over iterating all enemies; prefer events (`Touched` with per-object debounce state) over polling distance.

## Tag-driven systems (many instances, one behavior)

Bind behavior to a `CollectionService` tag, with setup and cleanup per instance, so streaming, cloning, and destruction all work with no polling.

```lua
--!strict
local CollectionService = game:GetService("CollectionService")

local function bindTag(tag: string, setup: (instance: Instance) -> () -> ()): () -> ()
	local cleanups: { [Instance]: () -> () } = {}

	local function onAdded(instance: Instance)
		if cleanups[instance] then
			return
		end
		cleanups[instance] = setup(instance)
	end

	local function onRemoved(instance: Instance)
		if local cleanup = cleanups[instance] then
			cleanups[instance] = nil
			cleanup()
		end
	end

	local added = CollectionService:GetInstanceAddedSignal(tag):Connect(onAdded)
	local removed = CollectionService:GetInstanceRemovedSignal(tag):Connect(onRemoved)
	for _, instance in CollectionService:GetTagged(tag) do
		task.spawn(onAdded, instance)
	end

	return function()
		added:Disconnect()
		removed:Disconnect()
		for instance, cleanup in cleanups do
			cleanups[instance] = nil
			cleanup()
		end
	end
end

return table.freeze({ bindTag = bindTag })
```

Server-authoritative tags only: a client can add tags to its own copy, so never let a client-side tag grant anything on the server.

## Batched replication

Mark changes during the tick, flush once, send deltas.

```lua
--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local stateRemote = ReplicatedStorage:WaitForChild("Remotes"):WaitForChild("StateDelta") :: UnreliableRemoteEvent
local dirty: { [number]: number } = {} -- entity id -> latest value

local function mark(entityId: number, value: number)
	dirty[entityId] = value -- later writes in the same tick overwrite earlier ones
end

RunService.Heartbeat:Connect(function()
	if next(dirty) == nil then
		return
	end
	stateRemote:FireAllClients(dirty) -- one payload per flush, never one per change
	table.clear(dirty)
end)

return table.freeze({ mark = mark })
```

Use `UnreliableRemoteEvent` only for loss-tolerant data such as positions that are resent continuously; send must-arrive state through a reliable remote. If the payload is large, pack it into a `buffer`. Reusing `dirty` right after `FireAllClients` is safe: the payload is captured at the call (verified in Studio: a table changed immediately after `FireClient` arrived unchanged on the client).

## Prediction with server authority

For responsive actions, the client plays a cosmetic result immediately and sends intent with a sequence number; the server validates, decides, and replies. The client keeps the cosmetic result if the reply confirms it and undoes it if rejected. The client never decides damage, currency, or position truth. Throttle intent remotes, and keep predicted effects visual only so a rejected one costs nothing.
