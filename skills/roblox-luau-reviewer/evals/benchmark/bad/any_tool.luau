-- EXPECT SEC-14: the client names any tool and gets it
local tools = game.ServerStorage.Tools
game.ReplicatedStorage.EquipTool.OnServerEvent:Connect(function(player, toolName)
	if type(toolName) ~= "string" then return end
	local tool = tools:FindFirstChild(toolName)
	if tool then
		tool:Clone().Parent = player.Backpack
	end
end)
