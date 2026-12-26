-- EXPECT PERF-05: one Heartbeat connection per NPC, never disconnected
local RunService = game:GetService("RunService")
for _, npc in workspace.Npcs:GetChildren() do
	RunService.Heartbeat:Connect(function()
		npc.Humanoid:MoveTo(workspace.Goal.Position)
	end)
end
