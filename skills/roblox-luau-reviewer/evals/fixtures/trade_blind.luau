--!strict
-- Planted: accept has no idea which offer the player saw.
local trades = {}

local function setOffer(trade, player, offer)
	trade.offers[player] = offer
	table.clear(trade.accepted)
end

local function acceptTrade(trade, player)
	trade.accepted[player] = true
end

return { trades = trades, setOffer = setOffer, acceptTrade = acceptTrade }
