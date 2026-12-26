-- EXPECT SEC-12
local RS = game:GetService("ReplicatedStorage")
local function giftCoins(sender, target, howMany)
	howMany = tonumber(howMany)
	if not howMany then return end
	if sender.leaderstats.Cash.Value < howMany then return end
	sender.leaderstats.Cash.Value = sender.leaderstats.Cash.Value - howMany
	target.leaderstats.Cash.Value = target.leaderstats.Cash.Value + howMany
end
RS.Events.Gift.OnServerEvent:Connect(giftCoins)
