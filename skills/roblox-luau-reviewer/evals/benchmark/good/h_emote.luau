--!strict
local emotes = { Wave = 507770239 }
local last: { [Player]: number } = {}
game.ReplicatedStorage.Emote.OnServerEvent:Connect(function(player: Player, emote: unknown)
	local id = if type(emote) == "string" then emotes[emote] else nil
	if not id or os.clock() - (last[player] or 0) < 2 then
		return
	end
	last[player] = os.clock()
	game.ReplicatedStorage.PlayEmote:FireAllClients(player, id)
end)
