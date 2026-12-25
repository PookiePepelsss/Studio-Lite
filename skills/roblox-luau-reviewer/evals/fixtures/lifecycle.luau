--!strict
local DataStoreService = game:GetService("DataStoreService")
local Players = game:GetService("Players")
local store = DataStoreService:GetDataStore("Data")
local lock = game.JobId

local function save(player: Player)
	store:UpdateAsync(tostring(player.UserId), function(old)
		return old, lock
	end)
end

Players.PlayerAdded:Connect(function(player: Player)
	player:SetAttribute("Ready", true)
end)
Players.PlayerRemoving:Connect(save)
game:BindToClose(function()
	for _, player in Players:GetPlayers() do
		save(player)
	end
end)
