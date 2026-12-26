-- EXPECT SEC-04: the client says how much damage it did
local hit = game.ReplicatedStorage.Events.Hit
hit.OnServerEvent:Connect(function(player, enemy, damage)
	enemy.Humanoid:TakeDamage(damage)
end)
