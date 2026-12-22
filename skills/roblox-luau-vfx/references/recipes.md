# Recipes

Each recipe lists layers and timing; build the template from them, then write the timeline. Values are starting points.

## Heavy slash impact (full example)

Template `ReplicatedStorage.Shared.Vfx.Templates.HeavySlash` (Model, PrimaryPart `Root`, anchored, non-colliding):

- `Root/Arc` Beam between two attachments on a curve (CurveSize0 4, CurveSize1 -4), streak texture, Width0 0 at rest.
- `Root/Impact/Flash` ParticleEmitter: star texture, Lifetime 0.08-0.12, Size 6 to 9, Transparency 0 to 1, LightEmission 1, ZOffset 2.
- `Root/Impact/Sparks`: spark texture, VelocityParallel, Speed 30-60, Drag 6, Lifetime 0.2-0.4, Squash -1.5 (negative stretches along travel), ZOffset 1.
- `Root/Impact/Smoke`: smoke flipbook OneShot, Lifetime 0.6-0.9, Size 3 to 6, LightEmission 0, Transparency 1 to 0.4 to 1, ZOffset -1.
- `Root/Ring` MeshPart ring, Neon, Size 1x0.2x1, Transparency 0.2.
- `Root/Light` PointLight, Brightness 0, Range 14.

```lua
--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local VfxTimeline = require(ReplicatedStorage.Shared.Vfx.VfxTimeline)

local template = ReplicatedStorage.Shared.Vfx.Templates.HeavySlash :: Model

local heavySlash: VfxTimeline.Spec = {
	template = template,
	duration = 1.2,
	steps = {
		-- arc opens fast: the slash itself
		{ at = 0, action = "tween", target = "Root/Arc", goal = { Width0 = 3, Width1 = 0.5 }, time = 0.06 },
		-- impact: shortest, brightest beat
		{ at = 0.06, action = "emit", target = "Root/Impact/Flash", count = 2 },
		{ at = 0.06, action = "tween", target = "Root/Light", goal = { Brightness = 6 }, time = 0.03 },
		{ at = 0.07, action = "emit", target = "Root/Impact/Sparks", count = 24 },
		{ at = 0.07, action = "shake", strength = 0.4 },
		{ at = 0.08, action = "tween", target = "Root/Ring", goal = { Size = Vector3.new(14, 0.2, 14), Transparency = 1 }, time = 0.35 },
		-- release and dissipation
		{ at = 0.1, action = "emit", target = "Root/Impact/Smoke", count = 6 },
		{ at = 0.1, action = "tween", target = "Root/Arc", goal = { Width0 = 0, Width1 = 0 }, time = 0.15, direction = Enum.EasingDirection.In },
		{ at = 0.1, action = "tween", target = "Root/Light", goal = { Brightness = 0 }, time = 0.25 },
	},
}

return heavySlash
```

## Hit spark (small)

Flash (2 particles, 0.08 s) + sparks (8-12, VelocityParallel, Drag) + target Highlight fill for 0.06 s. No shake for light hits.

## Shockwave

Ring mesh: Size from 1 to the radius in 0.25-0.4 s (Quad or Expo Out), Transparency 0.2 to 1 on the same tween; a Disc emitter (ShapeStyle Surface, Outward) for dust at the edge; ground decal fading over 1-2 s.

## Ground crack

Decal on a thin part flush with the ground: appears at full opacity on impact, holds 0.5 s, fades over 1.5 s. Pair with debris chunks (small parts or particles with gravity).

## Charge-up

Sparks gathering inward (Sphere shape, ShapeInOut Inward, LockedToPart), a core growing in Size, glow brightening, light rising, a riser sound; end with a 0.05-0.1 s compression (core shrinks) before release. Use `follow` to stay on the hand.

## Beam laser

Muzzle flash ring at the source; Beam with a Wrap texture and TextureSpeed 2-6, a thin white core beam with a wider colored beam behind (ZOffset), Width tweens to open and close; impact sparks and smoke at the end attachment; debris along the path for heavy lasers.

## Explosion (ultimate)

Dark hold (0.1-0.3 s), then: flash, large additive fireball flipbooks, radial streaks (VelocityParallel), shockwave ring, screen flash and bloom pulse, shake 0.6-0.8, embers (long lifetime, drag, slight upward acceleration), dark smoke behind; light falls off over 0.5 s.

## Black hole ultimate

Full timing, layers, and techniques in `advanced.md`.

## Aura

Looping, low rate: rising wisps (LockedToPart, slight upward acceleration), soft glow, occasional sparks. Keep it subtle so it does not hide the character; under 40 particles alive.

## Dash trail

Trail on two attachments across the body, Lifetime 0.15-0.25, WidthScale tapering to 0; afterimages optional (a few semi-transparent character clones fading over 0.2 s, client only); dust puff at start and end.

## Summon

Ground circle decal appears and spins; light shaft Beam rises; flame or energy flipbooks rise from the ground; the summoned model rises with an animation; burst of sparks when it is fully up; everything burns away into smoke.
