--!strict
local Players = game:GetService("Players")
local function greet(player: Player): string
	return "hi " .. player.Name
end
local function onPlayerAdded(player: Player)
	print(greet(player))
end
Players.PlayerAdded:Connect(onPlayerAdded)
for _, player in Players:GetPlayers() do
	onPlayerAdded(player)
end
