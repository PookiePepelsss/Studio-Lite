--!strict
local limiter = RateLimiter.new({ burst = 5, perSecond = 1 })
game.ReplicatedStorage.SetMusic.OnServerEvent:Connect(function(player: Player, enabled: unknown)
	if type(enabled) ~= "boolean" or not limiter.allow(player) then
		return
	end
	local data = PlayerData.get(player)
	if data then
		data.music = enabled
	end
end)
