--!strict
local Players = game:GetService("Players")
local function greet(player: Player): string
	return "hi " .. player.Name
end
Players.PlayerAdded:Connect(function(player: Player)
	print(greet(player))
end)
