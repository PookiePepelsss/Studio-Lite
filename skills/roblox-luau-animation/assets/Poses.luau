--!strict
-- Starting poses for hand-keyed R15 clips, as joint offsets for KeyframeBuilder.
-- Axis convention for default R15 joints (X right, Y up, Z back), from the joint frames:
--   +X rotation swings a limb forward and up; -X swings it back.
--   +Y rotation on UpperTorso or LowerTorso turns the body to its left.
--   +Z rotation moves the RIGHT arm out to the side and the LEFT arm across the body.
-- Confirm a pose in preview before building a whole clip on it.

local rad = math.rad

export type Pose = { [string]: CFrame }

local Poses = {}

-- Relaxed combat stance: knees soft, weight low, arms up and loose.
function Poses.ready(): Pose
	return {
		LowerTorso = CFrame.new(0, -0.15, 0),
		UpperTorso = CFrame.Angles(rad(8), rad(-10), 0),
		Head = CFrame.Angles(rad(-6), rad(10), 0),
		RightUpperArm = CFrame.Angles(rad(25), 0, rad(12)),
		RightLowerArm = CFrame.Angles(rad(35), 0, 0),
		LeftUpperArm = CFrame.Angles(rad(30), 0, rad(-12)),
		LeftLowerArm = CFrame.Angles(rad(40), 0, 0),
		RightUpperLeg = CFrame.Angles(rad(15), 0, 0),
		RightLowerLeg = CFrame.Angles(rad(-25), 0, 0),
		LeftUpperLeg = CFrame.Angles(rad(-5), 0, 0),
		LeftLowerLeg = CFrame.Angles(rad(-15), 0, 0),
	}
end

-- Sword raised in front, guarding: forearm high, torso square to the target.
function Poses.guard(): Pose
	return {
		LowerTorso = CFrame.new(0, -0.2, 0),
		UpperTorso = CFrame.Angles(rad(10), 0, 0),
		RightUpperArm = CFrame.Angles(rad(70), 0, rad(-10)),
		RightLowerArm = CFrame.Angles(rad(50), 0, 0),
		LeftUpperArm = CFrame.Angles(rad(45), 0, rad(-20)),
		LeftLowerArm = CFrame.Angles(rad(60), 0, 0),
		RightUpperLeg = CFrame.Angles(rad(20), 0, 0),
		RightLowerLeg = CFrame.Angles(rad(-30), 0, 0),
		LeftUpperLeg = CFrame.Angles(rad(-10), 0, 0),
		LeftLowerLeg = CFrame.Angles(rad(-20), 0, 0),
	}
end

-- Deep crouch: hips down, chest forward over the knees for balance.
function Poses.crouch(): Pose
	return {
		LowerTorso = CFrame.new(0, -0.9, 0),
		UpperTorso = CFrame.Angles(rad(25), 0, 0),
		Head = CFrame.Angles(rad(-20), 0, 0),
		RightUpperLeg = CFrame.Angles(rad(70), 0, 0),
		RightLowerLeg = CFrame.Angles(rad(-100), 0, 0),
		RightFoot = CFrame.Angles(rad(30), 0, 0),
		LeftUpperLeg = CFrame.Angles(rad(70), 0, 0),
		LeftLowerLeg = CFrame.Angles(rad(-100), 0, 0),
		LeftFoot = CFrame.Angles(rad(30), 0, 0),
		RightUpperArm = CFrame.Angles(rad(30), 0, rad(10)),
		LeftUpperArm = CFrame.Angles(rad(30), 0, rad(-10)),
	}
end

-- Forward lean for sprints: chest ahead of hips, head stays level.
function Poses.sprintLean(): Pose
	return {
		UpperTorso = CFrame.Angles(rad(18), 0, 0),
		Head = CFrame.Angles(rad(-14), 0, 0),
	}
end

-- Recoil from a hit to the front: chest snaps back, head lags, arms fly forward and out.
function Poses.hitFront(): Pose
	return {
		UpperTorso = CFrame.Angles(rad(-18), 0, 0),
		Head = CFrame.Angles(rad(12), 0, 0),
		RightUpperArm = CFrame.Angles(rad(35), 0, rad(25)),
		LeftUpperArm = CFrame.Angles(rad(35), 0, rad(-25)),
	}
end

-- Arms up in celebration.
function Poses.cheer(): Pose
	return {
		UpperTorso = CFrame.Angles(rad(-8), 0, 0),
		Head = CFrame.Angles(rad(-15), 0, 0),
		RightUpperArm = CFrame.Angles(rad(160), 0, rad(15)),
		RightLowerArm = CFrame.Angles(rad(10), 0, 0),
		LeftUpperArm = CFrame.Angles(rad(160), 0, rad(-15)),
		LeftLowerArm = CFrame.Angles(rad(10), 0, 0),
	}
end

-- Blends two poses (alpha 0 = a, 1 = b); joints missing from one side blend from rest.
function Poses.blend(a: Pose, b: Pose, alpha: number): Pose
	local result: Pose = {}
	for partName, offset in a do
		result[partName] = offset:Lerp(b[partName] or CFrame.identity, alpha)
	end
	for partName, offset in b do
		if result[partName] == nil then
			result[partName] = CFrame.identity:Lerp(offset, alpha)
		end
	end
	return result
end

return table.freeze(Poses)
