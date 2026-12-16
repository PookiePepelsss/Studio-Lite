# Performance

Measure before micro-optimizing. Use the MicroProfiler or wrap suspect code in `debug.profilebegin("name")` / `debug.profileend()`. Keep readable code unless a profile shows a problem.

Contents: hot-path allocation · tables and buffers · native · events not polling · network cost · Luau runtime facts · Roblox engine guidance.

## No allocation in hot paths

Hot paths: `Heartbeat`, `RenderStepped`, `Stepped`, `BindToRenderStep`, and per-event handlers that fire often.

Bad:

```lua
-- BAD: allocates every frame
RunService.Heartbeat:Connect(function(dt)
	for _, player in Players:GetPlayers() do -- new array every frame
		local info = { name = player.Name, t = dt } -- new table
		label.Text = "Players: " .. #Players:GetPlayers() -- new string
	end
end)
```

Good: build once, mutate in place, track membership with events.

```lua
--!strict
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local tracked: { [Player]: Humanoid } = {}

Players.PlayerAdded:Connect(function(player: Player)
	player.CharacterAdded:Connect(function(character: Model)
		if local humanoid = character:WaitForChild("Humanoid", 10) then
			if humanoid:IsA("Humanoid") then
				tracked[player] = humanoid
			end
		end
	end)
end)

Players.PlayerRemoving:Connect(function(player: Player)
	tracked[player] = nil
end)

RunService.Heartbeat:Connect(function(dt: number)
	for _, humanoid in tracked do
		-- read and write existing objects only; no tables, closures, or strings here
		humanoid.WalkSpeed = math.min(humanoid.WalkSpeed + dt, 16)
	end
end)
```

(Uses `if local`; swap for a nil-check if the feature is off. The `WaitForChild` timeout is an obvious inline literal.)

Typical hidden allocations: `{}` literals, closures, `..`, `string.format`, `Players:GetPlayers()`, `:GetChildren()`, `table.pack`, `Instance.new` per tick, `Vector3` boxed into tables. Move them outside the loop, or replace them with events and cached references.

## Tables, buffers, native

- Cache services and instance references at load: `local Players = game:GetService("Players")`.
- Known size: `table.create(n)` or `table.create(n, default)`. Reuse with `table.clear(t)`.
- Hot append: `t[#t + 1] = v` (cheaper than `table.insert` on hot paths).
- Packed data (replication payloads, grids, serialization): `buffer`.

```lua
--!strict
local function packPosition(position: Vector3): buffer
	local packed = buffer.create(12)
	buffer.writef32(packed, 0, position.X)
	buffer.writef32(packed, 4, position.Y)
	buffer.writef32(packed, 8, position.Z)
	return packed
end
```

- `@native` on a specific pure-number function beats file-level `--!native`; use file-level only when the whole module is numeric. Never on code that mostly calls Roblox APIs. Verify the attribute's availability in the target Studio.

```lua
--!strict
@native
local function dot2(ax: number, ay: number, bx: number, by: number): number
	return ax * bx + ay * by
end
```

## Events, not polling

Old:

```lua
-- OLD (shown for contrast, do not write)
while true do
	if part.Transparency > 0.5 then
		break
	end
	task.wait()
end
```

New:

```lua
--!strict
local function onceTransparent(part: BasePart, callback: () -> ())
	local connection: RBXScriptConnection
	connection = part:GetPropertyChangedSignal("Transparency"):Connect(function()
		if part.Transparency > 0.5 then
			connection:Disconnect()
			callback()
		end
	end)
end
```

Also: `CollectionService:GetInstanceAddedSignal(tag)` for tagged objects, `task.defer` to batch work to the end of the current cycle, `Humanoid.Died`, `Touched` with debounce state per object. A fixed-interval timer (autosave) is fine; busy-waiting for a state change is not.

## Network cost

- Batch: collect per-frame changes and send one remote per tick instead of one per change.
- Deltas: send what changed, not full state.
- `UnreliableRemoteEvent` for high-frequency, loss-tolerant data (cursor position, cosmetic effects). Never for state that must arrive (purchases, inventory).
- Keep payloads small: numbers over strings, `buffer` for packed arrays, quantize floats.
- Rate limit inbound remotes (see `anti-exploit.md`) so one client cannot flood the server.
- No per-frame remote calls or large payloads; throttle input-driven remotes.
- Do not create or destroy large instance trees in one frame; chunk them.
- Tween on the client, never the server; let clients build purely visual effects locally.
- Strip animation metadata from rigs that are cloned often.

## Luau runtime facts that shape code

Source: luau.org/performance (checked 2026-12-10). Use these to choose between equivalent forms; still measure before rewriting working code.

| Topic | Do | Avoid |
|---|---|---|
| Object shape | Create objects with every field in one table literal, same keys in the same order, so inline caching works | Adding fields later, varying keys per instance |
| Methods | `obj:Method()`; `__index` pointing directly at a table; methods on the metatable, data in the instance | `__index` functions, deep `__index` chains, `obj.Method(obj)` |
| Method caching | Call normally | Caching methods in locals (the docs say it does not help) |
| Globals | Locals everywhere | Custom globals; `getfenv`, `setfenv`, `loadstring` (they deoptimize the environment) |
| Builtins | Direct calls the compiler can see: `math.max(x, 1)`, or `local max = math.max` | Indirect or method forms where a builtin exists: `string.byte(s, i)` beats `s:byte(i)` |
| Numbers vs strings in `math` | Pass numbers to `math.*` | Passing strings (falls back to a slow path) |
| Iteration | Generalized `for k, v in t do` (as fast as `pairs`/`ipairs`, no setup call) | `for i = 1, #t` is slightly slower |
| Table creation | One literal with all fields; `table.create(n)` when the final size is known | Building a table field by field |
| Appending | `table.insert` when size is unknown; explicit index into a `table.create`d array for sequential fills; `t[#t + 1] = v` is fine in hot code (length is cached) | Re-measuring `#t` in a loop that you can hoist |
| Upvalues | Captured variables that are never reassigned are cheap (captured by value) | Mutable captured variables allocate an extra object per closure |
| Closures | Closures with no upvalues, or only immutable module-scope upvalues, may be reused by the compiler. Do not use function identity as a table key | Creating mutable-upvalue closures in hot paths |
| Vectors | `Vector3` math is native and does not allocate; prefer it to `{x, y, z}` tables | Per-frame tables for coordinates |
| GC | Avoid temporary tables and userdata in tight loops; the allocator is fast but each allocation adds GC work | Allocation inside per-frame code |
| Library | `table.find`, `table.move`, `table.sort` (introsort, O(n log n) worst case) are tuned | Hand-rolled linear search, bubble sorts |
| Weak tables | Add `s` to `__mode` only when you accept that keys can vanish during iteration | Iterating a shrinkable weak table and assuming stability |

Native codegen (`@native` / `--!native`) works on x64 and arm64, only on code you mark, and uses your type annotations rather than runtime analysis. That is why strict annotations matter for native functions. The page does not cover `buffer` or `table.clear`; use the Creator Docs for those.

## Roblox engine guidance (code side)

Source: Creator Docs "Roblox Performance Recommendations" (checked 2026-12-10). Art-side advice (meshes, textures, lighting, shadows) is out of scope for this skill.

**Scripts.** Spread large tasks across frames with `task.wait()`. Avoid recursive or large-scale serialization, deserialization, and deep clones of big tables. Enable native codegen only for suitable server-side numeric code.

**Physics.** Keep default adaptive stepping (fixed mode forces 240 Hz and costs much more). Anchor parts that need no simulation, such as static NPCs. Fewer constraints and joints; limit self-collision in mechanisms. Set `CanCollide`, `CanTouch`, `CanQuery` to false on parts that do not need them (also saves physics memory).

**NPCs and humanoids.**
- Use a Humanoid only where required; static NPCs can use an `AnimationController`.
- Disable unused states: `humanoid:SetStateEnabled(Enum.HumanoidStateType.Climbing, false)`.
- Pool NPC models that respawn often instead of destroying and recreating them. Spawn only when players are nearby, cull when they leave.
- Play NPC animations on the client with client-created Animators, ideally only near the player.
- Avoid changing avatar hierarchies, resizing, or frequent property changes after instantiation. For procedural animation, do not assume `Motor6D`: from February 18, 2027 every R15 avatar uses `AnimationConstraint` joints, and writing `C0`/`C1`/`Part0`/`Part1` errors. Find joints by class, set `joint.Transform = offset * joint.Transform` in a client `PreSimulation` handler (skip when `Animator.EvaluationThrottled`), and use `IKControl` for look-at. R6 and saved `Motor6D` rigs are unchanged.

**Memory leaks.** Watch `LuaHeap`, `InstanceCount`, and `PlaceScriptMemory` in the Developer Console; steady growth means a leak. The engine does not destroy `Player` or character connections when a user leaves, so you must:

```lua
--!strict
local Players = game:GetService("Players")

local connectionsByPlayer: { [Player]: { RBXScriptConnection } } = {}

Players.PlayerRemoving:Connect(function(player: Player)
	if local list = connectionsByPlayer[player] then
		for _, connection in list do
			connection:Disconnect()
		end
	end
	connectionsByPlayer[player] = nil -- per-player entries must not outlive the player
end)
```

Fill `connectionsByPlayer[player]` with each connection you make for that player or their character (`CharacterAdded`, `Died`, ...).

Also consider `Workspace.PlayerCharacterDestroyBehavior`, or clean up on `CharacterRemoving` with `task.defer` plus `Destroy`.

**Streaming.** With instance streaming on (default for new places), scripts that touch `Workspace` on join must not assume instances exist on the client: use `WaitForChild` with a timeout or `StreamingEnabled`-safe signals, and keep truly required models Persistent.

**Load times.** Keep `ReplicatedStorage` lean (large assets in `ServerStorage`, sent when needed) and `ReplicatedFirst` to loading-screen essentials. Use `ContentProvider:PreloadAsync()` only for loading-screen images, key menu images, and starting-area assets, never the whole Workspace. Defer non-essential startup work and spread initialization across frames.

**Measuring.** Tag custom code with `debug.profilebegin` / `debug.profileend`. MicroProfiler scopes worth knowing: `RunService.Heartbeat`, `PreSimulation`, `PostSimulation`, `physicsStepped`, `worldStep`, `stepHumanoid`, `stepAnimation`, `updateInvalidatedFastClusters` (investigate tags over 4 ms), `ProcessPackets` and "Allocate Bandwidth and Run Senders" (network cost).

## Additional notes and disputed claims

Sources: DevForum "Luau Optimizations and Using Them Consciously" (thread 3631483) and the vegorov-rbx Luau performance write-up, checked 2026-12-10. Treat anything marked unmeasured as a tie-breaker, never a reason to restructure working code.

- **Explicit `self` methods (unmeasured).** Defining methods with an explicit `self` parameter lets the compiler reuse one function instead of allocating a closure per object. No timings were published, so use it for objects created in bulk and do not rewrite existing classes for it.
- **"Localize everything" is not a rule.** Caching a dot-chain in a local was disputed in the thread: the cached version adds a `MOVE`, and with `print` removed the two were near equal, the cached one slightly behind at higher iteration counts. Those tests ran at `--!optimize 1` while Roblox uses level 2, so the result is unconfirmed. Cache instance references and services for clarity and to avoid repeated lookups across yields; do not cache methods or short chains for speed.
- **`-O2` inlining.** Only local functions are inlined; recursive calls are not. It can make `debug.traceback` and local inspection less faithful. Do not rely on inlining for correctness.
- **Metatables.** They still earn their place for inheritance, but they cost something on hot field reads. For hot data, keep fields on the instance and avoid `__index` function chains.
