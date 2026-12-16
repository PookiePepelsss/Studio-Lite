--!strict
local DataStoreService = game:GetService("DataStoreService")
local store = DataStoreService:GetDataStore("x")
local coins: { [Player]: number } = {}
remote.OnServerEvent:Connect(function(player, cost)
	if coins[player] >= cost then
		task.wait(0.1)
		coins[player] -= cost
	end
end)
local function save(p: Player)
	local d = store:GetAsync("k")
	store:SetAsync("k", d)
end
MarketplaceService.ProcessReceipt = function(info)
	return Enum.ProductPurchaseDecision.PurchaseGranted
end
