--!strict
local Players = game:GetService("Players")
Players.PlayerAdded:Connect(function(player: Player)
	task.wait(1)
	print(player.Name)
end)
