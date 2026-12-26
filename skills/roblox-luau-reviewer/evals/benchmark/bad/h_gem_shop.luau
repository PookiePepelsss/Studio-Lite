-- EXPECT SEC-18
local mps = game:GetService("MarketplaceService")
local function done(userId, id, bought)
	if bought then
		local plr = game.Players:GetPlayerByUserId(userId)
		plr.leaderstats.Gems.Value = plr.leaderstats.Gems.Value + 100
	end
end
mps.PromptProductPurchaseFinished:Connect(done)
