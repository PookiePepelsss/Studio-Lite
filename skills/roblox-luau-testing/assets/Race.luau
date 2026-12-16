--!strict
-- Runs several copies of an action at the same time to expose check-then-act races.
-- Needs the Roblox task library (Studio, execute_luau, Open Cloud). In Lune, pass require("@lune/task").

type TaskLibrary = {
	spawn: (any, ...any) -> thread,
	wait: (number?) -> number,
}

export type Outcome = { ok: boolean, value: any }

local Race = {}

-- Starts `copies` calls of action(index) before any of them finishes, then waits for all.
-- Put a yield inside the action (or the code under test) to reproduce real interleaving.
function Race.run(copies: number, action: (index: number) -> any, scheduler: TaskLibrary?): { Outcome }
	local taskLib: TaskLibrary = scheduler or (task :: any)
	local outcomes = table.create(copies) :: { Outcome }
	local remaining = copies
	local waiting = coroutine.running()
	local suspended = false

	for index = 1, copies do
		taskLib.spawn(function()
			local ok, value = pcall(action, index)
			outcomes[index] = { ok = ok, value = value }
			remaining -= 1
			if remaining == 0 and suspended then
				taskLib.spawn(waiting) -- resume the caller only once it has actually yielded
			end
		end)
	end
	if remaining > 0 then
		suspended = true
		coroutine.yield()
	end
	return outcomes
end

-- Counts outcomes whose value is truthy: use it to assert "exactly one succeeded".
function Race.countSuccesses(outcomes: { Outcome }): number
	local count = 0
	for _, outcome in outcomes do
		if outcome.ok and outcome.value then
			count += 1
		end
	end
	return count
end

return table.freeze(Race)
