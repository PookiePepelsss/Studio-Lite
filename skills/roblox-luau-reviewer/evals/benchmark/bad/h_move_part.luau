-- EXPECT SEC-13
game.ReplicatedStorage.PlaceFurniture.OnServerEvent:Connect(function(plr, model, cf)
	model.Parent = workspace
	model:PivotTo(cf)
end)
