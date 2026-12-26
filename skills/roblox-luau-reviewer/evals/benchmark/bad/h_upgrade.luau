-- EXPECT SEC-12
local ev = game.ReplicatedStorage.Upgrade
ev.OnServerEvent:Connect(function(plr, stat, levels)
	local cost = levels * 50
	local d = _G.Data[plr]
	if d.xp >= cost then
		d.xp = d.xp - cost
		d.stats[stat] = d.stats[stat] + levels
	end
end)
