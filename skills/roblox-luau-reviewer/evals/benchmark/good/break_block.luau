--!strict
local limiter = RateLimiter.new({ burst = 5, perSecond = 5 })
local function onBreak(player: Player, block: unknown)
	if typeof(block) ~= "Instance" or not limiter.allow(player) then
		return
	end
	if not block:IsA("BasePart") or not block:IsDescendantOf(workspace.Blocks) then
		return
	end
	local root = player.Character and player.Character.PrimaryPart
	if not root or (root.Position - block.Position).Magnitude > 15 then
		return
	end
	block:Destroy()
end
game.ReplicatedStorage.BreakBlock.OnServerEvent:Connect(onBreak)
