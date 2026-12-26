--!strict
local tools = game.ServerStorage.Tools
local limiter = RateLimiter.new({ burst = 3, perSecond = 1 })
game.ReplicatedStorage.EquipTool.OnServerEvent:Connect(function(player: Player, toolName: unknown)
	if type(toolName) ~= "string" or not limiter.allow(player) then
		return
	end
	local owned = Inventory.get(player)
	if not owned or not owned[toolName] then
		return
	end
	local tool = tools:FindFirstChild(toolName)
	if tool then
		tool:Clone().Parent = player.Backpack
	end
end)
