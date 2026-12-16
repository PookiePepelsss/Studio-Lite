--!strict
-- Cross-server lock on a MemoryStore hash map key: "only one server does this" (run the
-- matchmaker, start a weekly reset). The lock expires by itself if its server dies.

local HttpService = game:GetService("HttpService")
local MemoryStoreService = game:GetService("MemoryStoreService")

export type Lock = { map: MemoryStoreHashMap, key: string, token: string }

-- Returns the lock if this server now holds it, nil if another live server does or the call failed.
local function acquire(mapName: string, key: string, ttlSeconds: number): Lock?
	local map = MemoryStoreService:GetHashMap(mapName)
	local token = `{game.JobId}:{HttpService:GenerateGUID(false)}`
	local acquired = false
	local ok = pcall(function()
		map:UpdateAsync(key, function(current: any): any
			acquired = false
			if current ~= nil and current ~= "released" then
				return nil -- held by someone else: cancel the write
			end
			acquired = true
			return token
		end, ttlSeconds)
	end)
	if ok and acquired then
		return { map = map, key = key, token = token }
	end
	return nil
end

-- Extends a held lock; returns false if it expired or was taken, so the caller must stop its work.
local function renew(lock: Lock, ttlSeconds: number): boolean
	local stillHeld = false
	local ok = pcall(function()
		lock.map:UpdateAsync(lock.key, function(current: any): any
			stillHeld = current == lock.token
			return if stillHeld then lock.token else nil
		end, ttlSeconds)
	end)
	return ok and stillHeld
end

-- Releases only if this server still holds it (a short-lived marker instead of a delete,
-- so a lock taken by another server after ours expired is never removed by mistake).
local function release(lock: Lock)
	pcall(function()
		lock.map:UpdateAsync(lock.key, function(current: any): any
			return if current == lock.token then "released" else nil
		end, 1)
	end)
end

return table.freeze({ acquire = acquire, renew = renew, release = release })
