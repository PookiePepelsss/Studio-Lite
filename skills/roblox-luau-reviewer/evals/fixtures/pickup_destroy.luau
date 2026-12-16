--!strict
-- Grant then Destroy with no yield: still a dupe (verified in Studio, 8 of 8 same-frame touches granted).
local Players = game:GetService("Players")
local coins: { [Player]: number } = {}
coin.Touched:Connect(function(hit: BasePart)
	local player = Players:GetPlayerFromCharacter(hit.Parent)
	if not player then
		return
	end
	coins[player] += 10
	coin:Destroy()
end)
