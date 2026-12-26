-- EXPECT SEC-16: names can change hands; ids cannot
local admins = { "BuilderBob", "Alice" }
game.Players.PlayerAdded:Connect(function(player)
	player.Chatted:Connect(function(message)
		if table.find(admins, player.Name) and message == ":shutdown" then
			for _, other in game.Players:GetPlayers() do
				other:Kick("Server closed")
			end
		end
	end)
end)
