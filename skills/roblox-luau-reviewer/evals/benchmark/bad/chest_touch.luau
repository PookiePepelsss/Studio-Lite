-- EXPECT DUP-10: two feet in one frame open the chest twice
for _, chest in workspace.Chests:GetChildren() do
	chest.Touched:Connect(function(hit)
		local player = game.Players:GetPlayerFromCharacter(hit.Parent)
		if player then
			player.leaderstats.Coins.Value += 250
			chest:Destroy()
		end
	end)
end
