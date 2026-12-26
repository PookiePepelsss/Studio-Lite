--!strict
-- Smooth motion from updates that arrive unevenly, out of order, or not at all (unreliable
-- remotes). Shows the past by a small fixed delay, so there is normally a newer update to move
-- towards. One per moving thing, on the client.

export type Interpolator<Value> = {
	push: (time: number, value: Value) -> (), -- time: the server's clock when it was sent
	sample: (now: number) -> Value?, -- now: workspace:GetServerTimeNow(); nil before the first push
	clear: () -> (), -- after a teleport, or motion glides across the map
}

export type Options<Value> = {
	lerp: (from: Value, to: Value, alpha: number) -> Value,
	delaySeconds: number, -- about 2 to 3 send intervals: 0.1 for 20 updates a second
	maxExtrapolateSeconds: number, -- keep moving this long without updates, then hold still
}

local function new<Value>(options: Options<Value>): Interpolator<Value>
	const maxStored = 32
	local times: { number } = {}
	local values: { Value } = {}

	return {
		push = function(time: number, value: Value)
			local index = #times
			while index > 0 and times[index] > time do
				index -= 1
			end
			if index > 0 and times[index] == time then
				return -- duplicate
			end
			if index == 0 and #times >= 2 then
				return -- older than everything still in use
			end
			table.insert(times, index + 1, time)
			table.insert(values, index + 1, value)
			if #times > maxStored then
				table.remove(times, 1)
				table.remove(values, 1)
			end
		end,
		sample = function(now: number): Value?
			local target = now - options.delaySeconds
			local count = #times
			if count == 0 then
				return nil
			end
			-- Drop what can no longer be needed: keep one entry at or before the target.
			local first = 1
			while first < count - 1 and times[first + 1] <= target do
				first += 1
			end
			if first > 1 then
				table.move(times, first, count, 1)
				table.move(values, first, count, 1)
				for index = count - first + 2, count do
					times[index] = nil :: any
					values[index] = nil :: any
				end
				count = #times
			end
			if count == 1 or target <= times[1] then
				return values[1]
			end
			local fromTime, toTime = times[1], times[2]
			if count > 2 and target > toTime then
				fromTime, toTime = times[2], times[3]
				return options.lerp(values[2], values[3], math.min(1, (target - fromTime) / (toTime - fromTime)))
			end
			local reach = math.min(target, toTime + options.maxExtrapolateSeconds)
			return options.lerp(values[1], values[2], (reach - fromTime) / (toTime - fromTime))
		end,
		clear = function()
			table.clear(times)
			table.clear(values)
		end,
	}
end

return table.freeze({ new = new })
