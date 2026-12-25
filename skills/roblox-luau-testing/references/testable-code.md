# Making code testable

Tests need to replace the slow, random, or external parts. Do it by passing them in, not by editing behavior.

| Dependency | Inject as | Test double |
|---|---|---|
| DataStore | the store object (`GetDataStore` result) | `assets/MockDataStore.luau` |
| Time | `now: () -> number` | a counter the test advances |
| Randomness | a `Random` object | `Random.new(seed)` |
| Players / player objects | a minimal table with `UserId`, `Kick` | fake player table; record kicks |
| Remotes | the handler function, exported | call it directly with fuzzed arguments |
| Product catalog, prices | a table parameter | small fixed table |

Code that calls services directly can often be tested as it is with `MockRoblox` (`running-tests.md`); inject dependencies when you need finer control or when the module touches physics.

Shape: export the pure logic (`Shop.buy(state, player, itemId, catalog, now)`) and keep a thin wiring script that connects it to remotes and services. The wiring is covered by one integration test; the logic by many fast tests.

```lua
--!strict
export type Clock = () -> number

local function makeCooldown(durationSeconds: number, now: Clock)
	local lastUse: { [number]: number } = {}
	return function(userId: number): boolean
		local time = now()
		local previous = lastUse[userId]
		if previous and time - previous < durationSeconds then
			return false
		end
		lastUse[userId] = time
		return true
	end
end

return table.freeze({ makeCooldown = makeCooldown })
```

If the existing code calls services directly inside its logic, list the smallest change that exposes a seam and hand it to `roblox-luau-programming`; do not refactor while testing.
