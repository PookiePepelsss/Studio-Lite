--!strict
local Players = game:GetService("Players")
local DataStoreService = game:GetService("DataStoreService")
local store = DataStoreService:GetDataStore("PlayerData")
local cache = {}

local function load(player: Player)
	local ok, data = pcall(function()
		return store:GetAsync("p_" .. player.UserId)
	end)
	cache[player] = if ok and data then data else { coins = 0 }
end

local function save(plr: Player)
	pcall(function()
		store:SetAsync("p_" .. plr.UserId, cache[plr])
	end)
end

Players.PlayerAdded:Connect(load)
Players.PlayerRemoving:Connect(save)
for _, player in Players:GetPlayers() do
	load(player)
end
