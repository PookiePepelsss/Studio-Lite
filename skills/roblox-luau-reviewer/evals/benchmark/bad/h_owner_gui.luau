-- EXPECT SEC-16
local owner = "xX_Builder_Xx"
game.ReplicatedStorage.AdminCmd.OnServerEvent:Connect(function(plr, cmd, targetName)
	if plr.Name ~= owner then return end
	if cmd == "kick" then game.Players[targetName]:Kick() end
end)
