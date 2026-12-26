--!strict
local Players = game:GetService("Players")
local admins = { [123456] = true }
local function onPlayer(player: Player)
	if admins[player.UserId] then
		player:SetAttribute("Admin", true)
	end
	print(player.Name .. " joined")
end
Players.PlayerAdded:Connect(onPlayer)
for _, player in Players:GetPlayers() do
	onPlayer(player)
end
