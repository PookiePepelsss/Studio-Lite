-- EXPECT SEC-15: one client writes unfiltered text on every screen
local signs = game.ReplicatedStorage.SetSign
local lastUse = {}
signs.OnServerEvent:Connect(function(player, text)
	if type(text) ~= "string" or #text > 100 then return end
	if lastUse[player] and os.clock() - lastUse[player] < 1 then return end
	lastUse[player] = os.clock()
	signs:FireAllClients(player, text)
end)
