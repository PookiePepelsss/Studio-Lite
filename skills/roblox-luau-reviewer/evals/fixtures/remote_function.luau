--!strict
-- A RemoteFunction handler and a named RemoteEvent handler: both trust the client.
local buy: RemoteFunction = script.Buy
local sell: RemoteEvent = script.Sell

buy.OnServerInvoke = function(player, itemName, price)
	player.leaderstats.Coins.Value -= price
	return itemName
end

local function onSell(player, amount)
	player.leaderstats.Coins.Value += amount
end
sell.OnServerEvent:Connect(onSell)
