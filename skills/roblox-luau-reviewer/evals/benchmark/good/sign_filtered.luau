--!strict
local TextService = game:GetService("TextService")
local signs = game.ReplicatedStorage.SetSign
local lastUse: { [Player]: number } = {}
signs.OnServerEvent:Connect(function(player: Player, text: unknown)
	if type(text) ~= "string" or #text > 100 or os.clock() - (lastUse[player] or 0) < 1 then
		return
	end
	lastUse[player] = os.clock()
	local ok, filtered = pcall(function()
		return TextService:FilterStringAsync(text, player.UserId):GetNonChatStringForBroadcastAsync()
	end)
	if ok then
		signs:FireAllClients(player, filtered)
	end
end)
