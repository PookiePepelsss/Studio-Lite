-- EXPECT SEC-13: any part of the map, or another player, can be deleted
local breakRemote = game.ReplicatedStorage:WaitForChild("BreakBlock")
local function onBreak(player, block)
	if typeof(block) ~= "Instance" then
		return
	end
	block:Destroy()
	player.leaderstats.Blocks.Value += 1
end
breakRemote.OnServerEvent:Connect(onBreak)
