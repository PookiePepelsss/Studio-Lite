--!strict
-- Only clears a loading spinner; the grant is in ProcessReceipt elsewhere.
local MarketplaceService = game:GetService("MarketplaceService")
local spinner = script.Parent.Spinner
MarketplaceService.PromptProductPurchaseFinished:Connect(function()
	spinner.Visible = false
end)
