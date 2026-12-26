--!strict
local votes: { [Player]: string } = {}
local maps = { Desert = true, Forest = true }
game.ReplicatedStorage.Vote.OnServerEvent:Connect(function(player: Player, mapName: unknown)
	if type(mapName) == "string" and maps[mapName] then
		votes[player] = mapName
	end
end)
