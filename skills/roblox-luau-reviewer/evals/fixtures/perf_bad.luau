local RunService = game:GetService("RunService")
RunService.Heartbeat:Connect(function(dt)
	local list = game.Players:GetPlayers()
	label.Text = "n" .. #list
end)
while true do
	wait()
end
table.remove(queue, 1)
