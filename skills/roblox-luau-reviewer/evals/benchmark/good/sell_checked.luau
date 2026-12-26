--!strict
local remote = game.ReplicatedStorage.Remotes.SellWood
local last: { [Player]: number } = {}
remote.OnServerEvent:Connect(function(player: Player, count: unknown)
	if typeof(count) ~= "number" or count ~= count or count < 1 or count > 999 or count % 1 ~= 0 then
		return
	end
	if os.clock() - (last[player] or 0) < 0.2 then
		return
	end
	last[player] = os.clock()
	local data = Data[player]
	if data and data.wood >= count then
		data.wood -= count
		data.coins += count * 4
	end
end)
