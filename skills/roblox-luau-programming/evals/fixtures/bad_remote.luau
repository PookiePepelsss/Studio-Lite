--!strict
remote.OnServerEvent:Connect(function(player, damage)
	enemy.Humanoid:TakeDamage(damage)
end)
local r = Instance.new("Part", workspace)
fn:InvokeClient(player)
