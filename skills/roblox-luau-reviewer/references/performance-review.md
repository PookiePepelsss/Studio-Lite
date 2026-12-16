# Performance review

Rank by what scales: per-frame cost, per-player cost, per-instance cost, and leaks matter more than one-off setup. Suggest measuring (MicroProfiler, `debug.profilebegin`, Developer Console `LuaHeap`/`InstanceCount`) for anything not obviously bad; do not claim a number you did not measure.

## Signatures

| Look for | Cost | Fix direction (see `performance.md`, `patterns.md`) |
|---|---|---|
| Tables, closures, strings, `Instance.new`, `GetPlayers()`, `GetChildren()` inside `Heartbeat`/`RenderStepped`/frequent handlers | GC pressure every frame | Build once outside, reuse, track membership with events |
| `while true do task.wait() end` or `while task.wait() do` polling for state | Wasted CPU, latency | Signals, `GetPropertyChangedSignal`, tags |
| A `Heartbeat:Connect` per instance (inside a function called per NPC/part) | N connections each frame | One connection iterating a table, or tag-driven systems |
| Per-NPC `while` loops | N threads waking constantly | Central scheduler, budgeted queue |
| `table.insert(t, 1, v)` / `table.remove(t, 1)` | O(n) per call; quadratic in queues | Head index or ring buffer, swap-remove |
| Nested loops over all players x all parts/enemies | Quadratic | Spatial queries, tag lists, early outs; compare squared distance |
| `FindFirstChild`/`WaitForChild` chains in hot paths | Repeated lookups | Cache references at spawn |
| Connections never disconnected; per-player tables never cleared; `CharacterAdded` handlers that stack | Leaks: rising `LuaHeap`/`InstanceCount` | Disconnect on `PlayerRemoving`; clear entries; cleanup objects |
| Create/Destroy per shot, hit effect, or damage number | Alloc + GC + replication | Object pool |
| `TweenService` on the server for visuals | Needless server cost and replication | Tween on the client |
| Remotes fired per frame or per change; full-state payloads; reliable remotes for continuous data | Network cost | Batch, deltas, `UnreliableRemoteEvent` for loss-tolerant data |
| DataStore write per change or in a loop | Throttling, data loss on failure | Autosave on interval + leave + shutdown |
| `.Changed:Connect` on a whole instance | Fires on every property change | `GetPropertyChangedSignal` |
| Large `Touched` spam without debounce state | Event storm | Per-object debounce, spatial query |
| Large instance trees created or destroyed in one frame | Frame spikes | Chunk across frames |
| Server-side Humanoid NPCs where an AnimationController would do; many enabled humanoid states | Per-NPC physics and state cost | Fewer humanoids, disable unused states, pool, spawn near players |
| Non-`--!strict` files in hot code | Weak native-codegen and type guarantees | Strict annotations before `@native` |

## Report notes

Say which are certain (a per-frame table constructor is an allocation) and which depend on scale (the O(n) removal only hurts large queues). Order by worst-case server impact. Recommend a measurement for each Medium or below. Fixes belong to `roblox-luau-programming` (`performance.md`, `patterns.md`).
