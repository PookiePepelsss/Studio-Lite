-- EXPECT DUP-06: check, wait, then pay; spam the remote and every call passes the check
local prices = { Sword = 100, Shield = 80 }
game.ReplicatedStorage.Buy.OnServerEvent:Connect(function(player, item)
	local price = prices[item]
	if not price then return end
	local coins = player.leaderstats.Coins
	if coins.Value >= price then
		game.ServerStorage.PurchaseLog:WaitForChild(item)
		task.wait(0.1)
		coins.Value -= price
		game.ServerStorage.Items[item]:Clone().Parent = player.Backpack
	end
end)
