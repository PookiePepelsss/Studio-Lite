--!strict
remote.OnServerEvent:Connect(function(player, target)
	target.Humanoid:TakeDamage(10)
end)
