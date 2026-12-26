--!strict
-- EXPECT SEC-12: selling -5 wood takes coins from nobody and adds wood
local remote = game.ReplicatedStorage.Remotes.SellWood
local last: { [Player]: number } = {}
remote.OnServerEvent:Connect(function(player: Player, count: unknown)
	if typeof(count) ~= "number" or os.clock() - (last[player] or 0) < 0.2 then
		return
	end
	last[player] = os.clock()
	local data = Data[player]
	if data.wood >= count then
		data.wood -= count
		data.coins += count * 4
	end
end)
