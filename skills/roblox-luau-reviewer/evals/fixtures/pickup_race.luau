--!strict
local Players = game:GetService("Players")
local coins: { [Player]: number } = {}
coin.Touched:Connect(function(hit: BasePart)
	local player = Players:GetPlayerFromCharacter(hit.Parent)
	if not player then
		return
	end
	coins[player] += 10
	task.wait(0.2)
	coin:Destroy()
end)
