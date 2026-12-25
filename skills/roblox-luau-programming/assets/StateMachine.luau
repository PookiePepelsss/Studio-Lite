--!strict
-- Explicit states with allowed transitions, for combat, rounds, NPCs, and menus. Replaces piles
-- of booleans (isAttacking, isStunned, canMove) that can contradict each other.
-- Each state may start work and return a cleanup that runs when the state ends for any reason.

export type State = {
	to: { string }, -- states this one may change to
	enter: ((from: string?) -> (() -> ())?)?,
	after: { seconds: number, to: string }?, -- automatic change unless something else happens first
}

export type StateMachine = {
	get: () -> string,
	can: (state: string) -> boolean,
	change: (state: string) -> boolean, -- false (and nothing happens) when not allowed
	-- Death, round reset: skips the allowed list. Called inside a cleanup, it replaces the state
	-- that was about to start.
	force: (state: string) -> (),
	destroy: () -> (),
}

export type Scheduler = {
	delay: (seconds: number, callback: () -> ()) -> any,
	cancel: (handle: any) -> (),
}

local taskScheduler: Scheduler = {
	delay = function(seconds: number, callback: () -> ()): any
		return task.delay(seconds, callback)
	end,
	cancel = function(handle: any)
		if handle ~= coroutine.running() then
			task.cancel(handle)
		end
	end,
}

local function new(states: { [string]: State }, initial: string, scheduler: Scheduler?): StateMachine
	local schedule = scheduler or taskScheduler
	for name, state in states do
		for _, target in state.to do
			assert(states[target], `StateMachine: {name} leads to unknown state {target}`)
		end
		if state.after then
			assert(states[state.after.to], `StateMachine: {name} times out to unknown state {state.after.to}`)
		end
	end
	assert(states[initial], `StateMachine: unknown initial state {initial}`)

	local current = initial
	local cleanup: (() -> ())? = nil
	local timer: any = nil
	local visit = 0 -- identifies one stay in a state, so a late timer cannot act on the next
	local destroyed = false

	local enterState: (state: string, from: string?) -> ()

	local leaving = false
	local redirect: string? = nil -- set by a cleanup that asks for a different next state

	local function runCleanup(finish: () -> ())
		local ok, err = pcall(finish)
		if not ok then
			warn(`[StateMachine] cleanup of {current} failed: {err}`) -- must not block the change
		end
	end

	local function leave()
		if timer ~= nil then
			schedule.cancel(timer)
			timer = nil
		end
		local finish = cleanup
		cleanup = nil
		if finish then
			leaving = true
			runCleanup(finish)
			leaving = false
		end
	end

	local function move(target: string)
		local from = current
		leave()
		local state = redirect or target
		redirect = nil
		if destroyed then
			return -- the cleanup destroyed this machine
		end
		enterState(state, from)
	end

	function enterState(state: string, from: string?)
		current = state
		visit += 1
		local thisVisit = visit
		local definition = states[state]
		local timeout = definition.after
		if timeout then
			timer = schedule.delay(timeout.seconds, function()
				if not destroyed and visit == thisVisit then
					timer = nil
					move(timeout.to)
				end
			end)
		end
		if definition.enter then
			local finish = definition.enter(from)
			if visit == thisVisit and not destroyed then
				cleanup = finish
			elseif finish then
				runCleanup(finish) -- enter() already moved on, or destroyed the machine
			end
		end
	end

	local function can(state: string): boolean
		return not destroyed and not leaving and table.find(states[current].to, state) ~= nil
	end

	local function force(state: string)
		assert(states[state], `StateMachine: unknown state {state}`)
		if destroyed then
			return
		end
		if leaving then
			redirect = state -- called from a cleanup: go there instead, once the cleanup is done
			return
		end
		move(state)
	end

	enterState(initial, nil)

	return {
		get = function(): string
			return current
		end,
		can = can,
		change = function(state: string): boolean
			if not can(state) then
				return false
			end
			force(state)
			return true
		end,
		force = force,
		destroy = function()
			if not destroyed then
				destroyed = true
				leave()
			end
		end,
	}
end

return table.freeze({ new = new })
