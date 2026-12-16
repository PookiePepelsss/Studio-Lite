# Networking and security overview

Two threat sources: an exploiter controlling a client (every remote argument and every client-side value is attacker-controlled) and your own server failing (DataStore throttles, HTTP errors, shutdown races).

| Topic | File |
|---|---|
| Retry/HTTP/MemoryStore/marketplace wrapper | this file, "External calls" below |
| Persistence: keys, session locking, `UpdateAsync`, `BindToClose`, migrations, receipts | `datastore-and-saving.md` |
| Remote validation order, rate limiter, violations, movement and combat sanity checks, network ownership | `anti-exploit.md` |

Principles (server authority, boundary validation, quiet failure, secrets server-side, least privilege, guarded external calls, UTC time) are the rules in `SKILL.md`. Client-side checks are UX only; these rules reduce exploits but cannot guarantee none.

## External calls: retry template

Every DataStore, MemoryStore, HTTP, and marketplace call is wrapped in `pcall`. Retry only transient failures, with exponential backoff and jitter; never blind-retry a non-idempotent operation (a purchase, a POST without an idempotency key).

```lua
--!strict
-- ServerScriptService/Server/Retry.luau
local Retry = {}

export type Options = {
	maxAttempts: number,
	baseDelaySeconds: number,
	-- return false for errors that will never succeed (bad request, forbidden)
	isTransient: ((errorMessage: string) -> boolean)?,
}

function Retry.run<T>(options: Options, operation: () -> T): (boolean, T | string)
	for attempt = 1, options.maxAttempts do
		local ok, result = pcall(operation)
		if ok then
			return true, result
		end
		local message = tostring(result)
		local isTransient = options.isTransient
		if attempt == options.maxAttempts or (isTransient and not isTransient(message)) then
			return false, message
		end
		task.wait(options.baseDelaySeconds * 2 ^ (attempt - 1) + math.random())
	end
	return false, "no attempts made"
end

return table.freeze(Retry)
```

HTTP (keys in the Secrets store, never in source; only enabled on the server):

```lua
--!strict
local HttpService = game:GetService("HttpService")
local Retry = require(script.Parent.Retry)

local function postScore(userId: number, score: number): boolean
	-- generated once so every retry carries the same key and the server can dedupe
	local idempotencyKey = HttpService:GenerateGUID(false)
	local ok = Retry.run({ maxAttempts = 3, baseDelaySeconds = 1 }, function()
		return HttpService:RequestAsync({
			Url = "https://example.com/scores", -- placeholder endpoint
			Method = "POST",
			Headers = {
				["Content-Type"] = "application/json",
				["Authorization"] = HttpService:GetSecret("scoreApiKey"):AddPrefix("Bearer "),
				["Idempotency-Key"] = idempotencyKey,
			},
			Body = HttpService:JSONEncode({ userId = userId, score = score }),
		})
	end)
	return ok
end
```

Verify `GetSecret`/`AddPrefix` in the current Creator Docs before use. The idempotency key only helps if the endpoint honors it; otherwise do not retry the POST.

MemoryStore: same wrapper. Treat entries as expiring cache or coordination data (matchmaking, cross-server locks), never as the only copy of player data. Prefer `UpdateAsync` for read-modify-write, and give every write an expiration.

Marketplace: wrap `UserOwnsGamePassAsync`, `GetProductInfo`, and `PromptPurchase` flows in `pcall`; cache ownership results per player and invalidate on `PromptGamePassPurchaseFinished`. A failed ownership lookup means "unknown", not "not owned": do not revoke access on a lookup failure.
