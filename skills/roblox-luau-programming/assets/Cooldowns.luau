--!strict
-- Server-side cooldowns and charges per owner and action. The check and the spend are one call
-- with no yield, so spamming a remote can never slip two uses through.
-- Pass an injected clock in tests; the default is os.clock.

export type Rule = { seconds: number, charges: number? } -- charges refill one per `seconds`

export type Cooldowns<Owner> = {
	tryUse: (owner: Owner, action: string) -> boolean,
	remaining: (owner: Owner, action: string) -> number, -- seconds until the next use, for UI
	reset: (owner: Owner, action: string?) -> (),
	forget: (owner: Owner) -> (), -- call on PlayerRemoving
}

type State = { charges: number, updated: number }

local function new<Owner>(rules: { [string]: Rule }, clock: (() -> number)?): Cooldowns<Owner>
	local now = clock or os.clock
	local states: { [Owner]: { [string]: State } } = {}

	local function current(owner: Owner, action: string): (State, Rule, number)
		local rule = rules[action]
		assert(rule, `Cooldowns: no rule for {action}`)
		local capacity = rule.charges or 1
		local mine = states[owner]
		if not mine then
			mine = {}
			states[owner] = mine
		end
		local time = now()
		local state = mine[action]
		if not state then
			state = { charges = capacity, updated = time }
			mine[action] = state
		end
		-- Whole charges only, keeping the remainder, so frequent checks lose no progress.
		local gained = (time - state.updated) // rule.seconds
		if state.charges + gained >= capacity then
			state.charges = capacity
			state.updated = time
		elseif gained > 0 then
			state.charges += gained
			state.updated += gained * rule.seconds
		end
		return state, rule, time
	end

	return {
		tryUse = function(owner: Owner, action: string): boolean
			local state, _, time = current(owner, action)
			if state.charges < 1 then
				return false
			end
			state.charges -= 1
			-- A full stack was not refilling, so its timer starts now.
			if state.charges + 1 == (rules[action].charges or 1) then
				state.updated = time
			end
			return true
		end,
		remaining = function(owner: Owner, action: string): number
			local state, rule, time = current(owner, action)
			return if state.charges >= 1 then 0 else math.max(0, rule.seconds - (time - state.updated))
		end,
		reset = function(owner: Owner, action: string?)
			local mine = states[owner]
			if mine and action then
				mine[action] = nil
			else
				states[owner] = nil
			end
		end,
		forget = function(owner: Owner)
			states[owner] = nil
		end,
	}
end

return table.freeze({ new = new })
