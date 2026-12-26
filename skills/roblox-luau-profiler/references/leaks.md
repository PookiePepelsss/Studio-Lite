# Leak hunting

1. **Confirm growth.** Same player count, same activity, Memory tab LuaHeap and InstanceCount over 10-30 minutes. Flat after warmup is fine; a steady slope is a leak.
2. **Isolate by churn.** Leaks usually scale with events: players joining and leaving, characters respawning, rounds starting, NPCs spawning. Repeat one churn type many times (in Studio, a test harness that fires PlayerAdded/PlayerRemoving handlers with fake players, or respawn loops) and watch which one moves the graph.
3. **Compare LuauHeap snapshots** before and after the churn burst; look for growing tables, closures, and connections.
4. **Find the owner.** Usual suspects:
   - `Player`/character connections never disconnected (the engine does not clean them up on leave).
   - Tables keyed by Player, character, or Instance never cleared.
   - Instances created and parented to nil (cloned templates, pooled items with no cap).
   - Threads waiting forever (`WaitForChild` with no timeout, events that never fire).
   - Caches with no size limit.
5. **Fix and repeat step 1.** Hand the fix to `roblox-luau-programming`; a regression test (join/leave 1000 fake players, tables back to starting size) goes to `roblox-luau-testing`.

## Name the leaking instances

```lua
--!strict
local Census = require(script.Parent.Census)

local before = Census.take(workspace)
task.wait(600) -- same player count, same phase of the round as the first count
for _, growth in Census.compare(before, Census.take(workspace), 20) do
	print(growth.group, growth.before, "->", growth.after) -- "Part in Workspace.Effects 5 -> 845"
end
```

The group names the folder, and the folder names the script that fills it. If instance counts are flat and `LuaHeap` still rises, the leak is in tables or connections: use a LuauHeap snapshot.
