# Performance testing

Measure; never estimate in the report. Numbers from Studio differ from live servers, so compare before/after on the same machine and say so.

## Micro-benchmark

```lua
--!strict
local function benchmark(name: string, iterations: number, body: () -> ()): number
	for _ = 1, math.min(iterations, 1000) do
		body() -- warm up
	end
	local start = os.clock()
	for _ = 1, iterations do
		body()
	end
	local perCallMicroseconds = (os.clock() - start) / iterations * 1e6
	print(`{name}: {string.format("%.3f", perCallMicroseconds)} us/call`)
	return perCallMicroseconds
end

return table.freeze({ benchmark = benchmark })
```

Assert against a budget derived from the frame: a per-frame system that must fit in 0.5 ms with 100 entities gets `expect(perEntity * 100 < 500)`.

## Allocation and leaks

- Allocation per call: read `gcinfo()` (Luau heap in KB) before and after many iterations. `collectgarbage("count")` is deprecated in Roblox's type definitions; use `gcinfo()`. GC can run mid-measurement, so repeat and take the minimum, and treat it as a rough signal.
- Leaks: simulate join/leave cycles (call the PlayerAdded and PlayerRemoving handlers with fake players 1000 times); per-player tables and connection lists must return to their starting size.
- In a live Studio session, watch the Developer Console `LuaHeap` and `InstanceCount`, and profile with the MicroProfiler and `debug.profilebegin`/`debug.profileend` tags.

## Load and network

- Stress: 50+ fake entities in the system under test, timed per tick.
- Remote volume: count calls per second in a wrapper during a play session; flag anything firing every frame.
