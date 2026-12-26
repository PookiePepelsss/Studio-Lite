--!strict
local limiter = RateLimiter.new({ burst = 4, perSecond = 4 })
game.ReplicatedStorage.Place.OnServerEvent:Connect(function(player: Player, kind: unknown, x: unknown, z: unknown)
	if type(kind) ~= "string" or type(x) ~= "number" or type(z) ~= "number" or not limiter.allow(player) then
		return
	end
	local plot = Plots.of(player)
	local entry = Catalog.furniture[kind]
	if not plot or not entry or not plot:contains(x, z) or not Inventory.take(player, kind) then
		return
	end
	local model = entry.model:Clone()
	model:PivotTo(plot:gridPoint(x, z))
	model.Parent = plot.folder
end)
