--!strict
-- One big function that builds a switch: the read and the write are separate steps. The map is memory, not a save.
local DataStoreService = game:GetService("DataStoreService")
local MemoryStoreService = game:GetService("MemoryStoreService")
local Players = game:GetService("Players")
local bans = DataStoreService:GetDataStore("Switches")
local ok, map = pcall(MemoryStoreService.GetHashMap, MemoryStoreService, "Online")
local online = ok and map or nil

local function leave(player: Player)
	local key = tostring(player.UserId)
	online:SetAsync(key, online:GetAsync(key), 60)
end
Players.PlayerRemoving:Connect(leave)

local function newSwitch(key: string)
	local switch = {}
	function switch.isOn(): boolean
		local ok, value = pcall(bans.GetAsync, bans, key)
		return ok and value == true
	end
	function switch.set(value: boolean)
		pcall(function()
			bans:SetAsync(key, { on = value, at = os.time() })
		end)
	end
	return switch
end

return newSwitch
