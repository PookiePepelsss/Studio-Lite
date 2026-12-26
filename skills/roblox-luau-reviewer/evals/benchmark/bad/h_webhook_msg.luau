-- EXPECT SEC-17
local http = game:GetService("HttpService")
game.ReplicatedStorage.Report.OnServerEvent:Connect(function(plr, reason)
	http:PostAsync(_G.reportUrl, http:JSONEncode({ content = reason }))
end)
