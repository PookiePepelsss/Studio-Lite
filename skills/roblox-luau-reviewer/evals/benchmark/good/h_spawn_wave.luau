--!strict
local function spawnWave(count: number, enemyName: string)
	local template = game.ServerStorage.Enemies:FindFirstChild(enemyName)
	for index = 1, count do
		local enemy = template:Clone()
		enemy:PivotTo(workspace.Spawns[index % 4 + 1].CFrame)
		enemy.Parent = workspace.Enemies
		task.wait(0.2)
	end
end
return spawnWave
