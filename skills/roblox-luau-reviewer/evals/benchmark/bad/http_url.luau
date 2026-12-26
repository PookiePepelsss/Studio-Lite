-- EXPECT SEC-17: the client chooses where the server sends requests
local HttpService = game:GetService("HttpService")
local cooldown = {}
game.ReplicatedStorage.LoadImage.OnServerInvoke = function(player, url)
	if type(url) ~= "string" or cooldown[player] then return nil end
	cooldown[player] = true
	local ok, body = pcall(HttpService.GetAsync, HttpService, url)
	cooldown[player] = nil
	return ok and body
end
