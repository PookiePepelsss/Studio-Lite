# Recipes

Directions of rotation depend on each joint's frame: preview the first key and flip signs if a limb moves the wrong way, then write the rest.

## Sword slash (hand-keyed, code-built)

```lua
--!strict
local ServerStorage = game:GetService("ServerStorage")
local KeyframeBuilder = require(ServerStorage.AnimationTools.KeyframeBuilder)

local rad = math.rad

-- Ready -> anticipation -> strike (marker) -> overshoot -> follow-through -> recovery.
-- Shoulder leads, elbow and hand trail by a key or ease, which reads as overlap.
local slash = KeyframeBuilder.build({
	name = "SwordSlash",
	loop = false,
	priority = Enum.AnimationPriority.Action,
	keys = {
		{ time = 0, poses = {
			UpperTorso = CFrame.Angles(0, 0, 0),
			RightUpperArm = CFrame.Angles(rad(10), 0, rad(-10)),
			RightLowerArm = CFrame.Angles(rad(15), 0, 0),
		} },
		{ time = 0.2, poses = { -- anticipation: coil away from the target
			UpperTorso = CFrame.Angles(0, rad(-35), 0),
			RightUpperArm = CFrame.Angles(rad(120), 0, rad(-30)),
			RightLowerArm = CFrame.Angles(rad(60), 0, 0),
		}, direction = Enum.PoseEasingDirection.Out },
		{ time = 0.3, marker = "Hit", poses = { -- strike: fast, through the target
			UpperTorso = CFrame.Angles(0, rad(30), 0),
			RightUpperArm = CFrame.Angles(rad(20), 0, rad(40)),
			RightLowerArm = CFrame.Angles(rad(10), 0, 0),
		}, direction = Enum.PoseEasingDirection.Out },
		{ time = 0.36, poses = { -- overshoot and impact hold
			UpperTorso = CFrame.Angles(0, rad(36), 0),
			RightUpperArm = CFrame.Angles(rad(10), 0, rad(48)),
		} },
		{ time = 0.55, poses = { -- follow-through: chest leads, arm trails
			UpperTorso = CFrame.Angles(0, rad(20), 0),
			RightUpperArm = CFrame.Angles(rad(-10), 0, rad(35)),
			RightLowerArm = CFrame.Angles(rad(25), 0, 0),
		} },
		{ time = 0.75, poses = { -- recovery to ready
			UpperTorso = CFrame.Angles(0, 0, 0),
			RightUpperArm = CFrame.Angles(rad(10), 0, rad(-10)),
			RightLowerArm = CFrame.Angles(rad(15), 0, 0),
		} },
	},
})
slash.Parent = ServerStorage

return slash
```

Timing check: anticipation 0.2 s, strike 0.1 s (2:1 contrast), overshoot 0.06 s, follow-through 0.19 s, recovery 0.2 s, matching the medium attack row in `principles.md`.

## Idle breathing loop

Length 3 s, loop. Keys at 0, 1.5, 3: `UpperTorso` pitches back 1.5 degrees at 1.5 s; `Head` counter-rotates 1 degree so the gaze stays level; both upper arms rotate out 2 degrees, keyed at 1.6 s so they trail the chest. The last key repeats the first exactly (the builder checks this).

## Walk and run cycles

Prefer generation or the Animation Editor for full cycles, then match playback speed to movement speed (or drive a Blend1D graph by speed). Per step: contact (heel down, hips mid), down (hips lowest, knee bent), passing (support leg straight, hips rising), up (push-off, hips highest). Arms swing opposite the legs and trail the shoulders by 1-2 frames.

## Combo attacks

Each hit is its own clip with its own anticipation, sharing a ready pose at start and end so they chain. Gameplay input during the last 30-40% of a clip queues the next one (input buffering); the next clip starts with a 0.05-0.1 s fade. A state machine in an Animation Graph handles the chaining with parameters (`ComboStep`, `IsAttacking`).

## Hit reaction

Direction-aware: pick front, back, left, or right clips from the attacker's direction relative to the target's look vector. 2-3 frame snap away, 0.2-0.4 s recovery, at Action2 so it overrides attack arms. Server decides the hit; clients play the reaction.

## Death

Either a clip (anticipation, fall, floor impact, small bounce, settle) or a ragdoll: set `StarterPlayer.CharacterBreakJointsOnDeath = false` and switch joints to physics per the current ragdoll guidance for AnimationConstraint rigs.

## Tool and object motion

Tool swings: a character clip at Action with the tool welded to the hand; never animate the tool separately with its own physics. Doors and chests: server sets an attribute (`Open = true`); clients tween the hinge with easing (0.4-0.8 s, Quad or Back Out for a small overshoot on chests).
