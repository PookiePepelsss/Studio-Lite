--!strict
local Players = game:GetService("Players")
local claimed: { [BasePart]: boolean } = {}
for _, chest in workspace.Chests:GetChildren() do
	chest.Touched:Connect(function(hit: BasePart)
		local player = Players:GetPlayerFromCharacter(hit.Parent :: Model)
		if not player or claimed[chest] then
			return
		end
		claimed[chest] = true
		player.leaderstats.Coins.Value += 250
		chest:Destroy()
	end)
end
