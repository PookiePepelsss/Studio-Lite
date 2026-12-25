--!strict
-- Whole-value writes, timers, and method names in text: nothing here loses data.
local DataStoreService = game:GetService("DataStoreService")
local HttpService = game:GetService("HttpService")
local METHODS = { "GetAsync", "SetAsync", "UpdateAsync" }
local BUDGETS = { GetAsync = Enum.DataStoreRequestType.GetAsync, SetAsync = Enum.DataStoreRequestType.SetIncrementAsync }
local bans = DataStoreService:GetDataStore("Bans")
local REFRESH = 60

local function readBan(userId: number): any
	local ok, value = pcall(bans.GetAsync, bans, "ban_" .. userId)
	return if ok then value else nil
end

local function writeBan(userId: number, reason: string)
	pcall(function()
		bans:SetAsync("ban_" .. userId, { reason = reason, at = os.time() })
	end)
end

local function linkServer(serverId: string, owner: number)
	local ok = pcall(function()
		return bans:GetAsync("owner_" .. owner)
	end)
	if ok then
		pcall(bans.SetAsync, bans, "server_" .. serverId, owner)
	end
end

local function fetch(url: string): string
	return HttpService:GetAsync(url)
end

task.spawn(function()
	while true do
		task.wait(REFRESH)
		print(#METHODS, BUDGETS)
	end
end)

return { read = readBan, write = writeBan, link = linkServer, fetch = fetch }
