-- EXPECT SEC-15
game.ReplicatedStorage.SetTitle.OnServerEvent:Connect(function(plr, title)
	local head = plr.Character.Head
	head.Tag.Label.Text = title
end)
