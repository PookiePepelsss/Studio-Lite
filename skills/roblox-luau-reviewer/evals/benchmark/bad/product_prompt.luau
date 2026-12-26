-- EXPECT SEC-18: this event is only a hint from the client; it can be faked without paying
local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
MarketplaceService.PromptProductPurchaseFinished:Connect(function(userId, productId, wasPurchased)
	local player = Players:GetPlayerByUserId(userId)
	if wasPurchased and player and productId == 111222 then
		player.leaderstats.Gems.Value += 500
	end
end)
