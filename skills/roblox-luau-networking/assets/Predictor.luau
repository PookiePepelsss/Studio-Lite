--!strict
-- Client-side prediction for state the player changes: show the result now, and correct it when
-- the server answers. Client and server run the same `step`; the server's answer always wins.
-- For looks only: never predict currency, items, or anything another player relies on.

export type Predictor<State, Input> = {
	-- Applies an input at once. Send the returned sequence number with it. Nil when too many inputs
	-- are waiting for an answer: ignore the input, the connection is failing.
	predict: (input: Input) -> number?,
	-- The server's state after it handled every input up to `sequence`. Late answers are ignored.
	confirm: (sequence: number, serverState: State) -> (),
	get: () -> State, -- predicted state, for display
	pending: () -> number,
}

-- `step` returns a new state and must not change the old one, or a correction replays on damaged data.
local function new<State, Input>(initial: State, step: (state: State, input: Input) -> State, maxPending: number?): Predictor<State, Input>
	local limit = maxPending or 64
	local confirmed = initial
	local predicted = initial
	local confirmedSequence = 0
	local nextSequence = 1
	local waiting: { { sequence: number, input: Input } } = {}

	return {
		predict = function(input: Input): number?
			if #waiting >= limit then
				return nil
			end
			local sequence = nextSequence
			nextSequence += 1
			waiting[#waiting + 1] = { sequence = sequence, input = input }
			predicted = step(predicted, input)
			return sequence
		end,
		confirm = function(sequence: number, serverState: State)
			if sequence < confirmedSequence then
				return
			end
			confirmedSequence = sequence
			confirmed = serverState
			local kept: { { sequence: number, input: Input } } = {}
			local state = confirmed
			for _, entry in waiting do
				if entry.sequence > sequence then
					kept[#kept + 1] = entry
					state = step(state, entry.input)
				end
			end
			waiting = kept
			predicted = state
		end,
		get = function(): State
			return predicted
		end,
		pending = function(): number
			return #waiting
		end,
	}
end

return table.freeze({ new = new })
