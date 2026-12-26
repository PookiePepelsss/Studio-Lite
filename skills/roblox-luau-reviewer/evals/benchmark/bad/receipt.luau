-- EXPECT DUP-05: says granted without recording the purchase
local MarketplaceService = game:GetService("MarketplaceService")
MarketplaceService.ProcessReceipt = function(info)
	local player = game.Players:GetPlayerByUserId(info.PlayerId)
	if player then
		player.leaderstats.Gems.Value += 100
	end
	return Enum.ProductPurchaseDecision.PurchaseGranted
end
