--!strict
-- Runs an external call (DataStore, MemoryStore, HTTP, marketplace) with backoff and jitter.
-- Only for operations that are safe to repeat: a write may have landed even when the call errored.

export type Options = {
	maxAttempts: number,
	baseDelaySeconds: number, -- doubles after each failure
	maxDelaySeconds: number?,
	-- Return false for errors that will never succeed (bad request, forbidden).
	isTransient: ((errorMessage: string) -> boolean)?,
}

local function run<T>(options: Options, operation: () -> T): (boolean, T | string)
	local message = "no attempts made"
	for attempt = 1, options.maxAttempts do
		local ok, result = pcall(operation)
		if ok then
			return true, result
		end
		message = tostring(result)
		local isTransient = options.isTransient
		if attempt == options.maxAttempts or (isTransient and not isTransient(message)) then
			break
		end
		local delaySeconds = math.min(options.baseDelaySeconds * 2 ^ (attempt - 1), options.maxDelaySeconds or 30)
		task.wait(delaySeconds * (1 + math.random() * 0.5)) -- jitter: servers must not retry in step
	end
	return false, message
end

return table.freeze({ run = run })
