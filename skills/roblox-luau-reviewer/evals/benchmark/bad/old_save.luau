-- EXPECT DUP-01: the classic tutorial save
local store = game:GetService("DataStoreService"):GetDataStore("PlayerStats")
game.Players.PlayerAdded:Connect(function(player)
	local coins = Instance.new("IntValue")
	coins.Name = "Coins"
	coins.Parent = player
	coins.Value = store:GetAsync(player.UserId) or 0
end)
game.Players.PlayerRemoving:Connect(function(player)
	store:SetAsync(player.UserId, player.Coins.Value)
end)
