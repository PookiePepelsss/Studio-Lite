--!strict
-- Server-side melee hitbox: sweeps a box in front of the attacker over the active frames and
-- reports each character once. The client never says who was hit.
-- Sample a few times instead of once: fast swings and moving targets fall between single checks.

local Players = game:GetService("Players")

export type Options = {
	size: Vector3,
	offset: CFrame, -- from the attacker's root, e.g. CFrame.new(0, 0, -4)
	seconds: number, -- active window
	samples: number?, -- checks across the window (default 4)
	wallCheck: boolean?, -- skip targets behind level geometry (default true)
	canHit: ((target: Model) -> boolean)?, -- teams, invulnerability, blocking
}

local sight = RaycastParams.new()
sight.FilterType = Enum.RaycastFilterType.Exclude
sight.RespectCanCollide = true -- trigger zones and decoration are not walls

local function characterOf(part: Instance): (Model?, Humanoid?)
	local model = part:FindFirstAncestorOfClass("Model")
	-- A held weapon or accessory can be its own model inside the character.
	while model do
		local humanoid = model:FindFirstChildOfClass("Humanoid")
		if humanoid then
			return model, humanoid
		end
		model = model:FindFirstAncestorOfClass("Model")
	end
	return nil, nil
end

-- True when level geometry stands between them. Other characters do not block: otherwise a
-- player hides behind a teammate, and a swing into a crowd hits only the front row.
local function blocked(from: Vector3, target: BasePart, ignore: { Instance }): boolean
	const maxCharactersInWay = 8
	for _ = 1, maxCharactersInWay do
		sight.FilterDescendantsInstances = ignore
		local hit = workspace:Raycast(from, target.Position - from, sight)
		if not hit then
			return false
		end
		local bystander = characterOf(hit.Instance)
		if not bystander then
			return true
		end
		ignore[#ignore + 1] = bystander
	end
	return false
end

-- Yields for the active window. `onHit` runs once per character and must not yield.
local function sweep(attacker: Model, options: Options, onHit: (target: Model, humanoid: Humanoid) -> ()): number
	local root = attacker:FindFirstChild("HumanoidRootPart")
	local self = attacker:FindFirstChildOfClass("Humanoid")
	if not root or not root:IsA("BasePart") or not self then
		return 0
	end
	local overlap = OverlapParams.new()
	overlap.FilterType = Enum.RaycastFilterType.Exclude
	overlap.FilterDescendantsInstances = { attacker }

	local seen: { [Model]: boolean } = {}
	local hits = 0
	local samples = math.max(1, options.samples or 4)
	for sample = 1, samples do
		if not root:IsDescendantOf(workspace) or self.Health <= 0 then
			break -- the attacker died or left mid-swing
		end
		for _, part in workspace:GetPartBoundsInBox(root.CFrame * options.offset, options.size, overlap) do
			local target, humanoid = characterOf(part)
			if not target or not humanoid or seen[target] or humanoid.Health <= 0 then
				continue
			end
			local targetRoot = target:FindFirstChild("HumanoidRootPart")
			if not targetRoot or not targetRoot:IsA("BasePart") then
				continue
			end
			if options.canHit and not options.canHit(target) then
				continue
			end
			if options.wallCheck ~= false and blocked(root.Position, targetRoot, { attacker, target }) then
				continue -- not marked as seen: they may step out from cover during the window
			end
			seen[target] = true
			hits += 1
			onHit(target, humanoid)
		end
		if sample < samples then
			task.wait(options.seconds / (samples - 1)) -- the last check lands on the last active frame
		end
	end
	return hits
end

-- True when both are players on the same team; pass its negation as `canHit` for no friendly fire.
local function sameTeam(first: Model, second: Model): boolean
	local a, b = Players:GetPlayerFromCharacter(first), Players:GetPlayerFromCharacter(second)
	return a ~= nil and b ~= nil and a.Team ~= nil and a.Team == b.Team
end

return table.freeze({ sweep = sweep, sameTeam = sameTeam })
