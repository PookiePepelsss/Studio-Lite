--!strict
local Players = game:GetService("Players")
local coins: { [Player]: number } = {}
local claimed = false
coin.Touched:Connect(function(hit: BasePart)
	if claimed then
		return
	end
	local player = Players:GetPlayerFromCharacter(hit.Parent)
	if not player then
		return
	end
	claimed = true -- claim before granting
	coins[player] += 10
	coin:Destroy()
end)
