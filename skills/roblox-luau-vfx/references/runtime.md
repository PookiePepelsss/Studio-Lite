# Runtime

## Where effects run

- **Clients play effects; the server never builds them.** The server sends one small event per cast through the networking registry (`roblox-luau-networking`): effect name, origin CFrame or attacker and target, and `workspace:GetServerTimeNow()` at cast.
- **The caster plays immediately** on input (prediction) and the server confirms the cast; other clients play on the event and skip ahead by the elapsed time for long effects (start the timeline at `now - castTime` and drop steps already past).
- Effects never decide anything: damage and hits stay server-side. An effect that shows a hit the server rejected is a cosmetic misprediction, so keep predicted effects short.
- Time hits to animation markers on the caster (`roblox-luau-animation`): the marker triggers the effect, the server decides the damage.

```lua
--!strict
-- Client: plays effects the server announces. The registry validated the payload's shape.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Net = require(ReplicatedStorage.Shared.Net)
local VfxTimeline = require(ReplicatedStorage.Shared.Vfx.VfxTimeline)
local Effects = require(ReplicatedStorage.Shared.Vfx.Effects) -- name -> Spec

local castRemote = Net.remote("CastEffect") :: RemoteEvent
castRemote.OnClientEvent:Connect(function(effectName: string, origin: CFrame)
	local spec = Effects[effectName]
	if spec then
		VfxTimeline.play(spec, origin)
	end
end)
```

## Pooling and cleanup

- `VfxTimeline` pools up to 8 copies per template, restores tweened properties, cancels tweens, clears particles, and destroys extras.
- `spec.duration` must cover the last step plus the longest particle lifetime, or particles are cut off.
- Effects that follow a part (auras, charge-ups) pass `follow`; when the part leaves, the effect still ends at its duration.

## Quality and accessibility

- `VfxTimeline` scales emit counts by the player's graphics quality (0.4x at the lowest manual level).
- Distance culling: effects beyond `maxDistance` (default 300 studs) from the camera are skipped.
- Camera shake is cut to a quarter when the engine reports reduced motion; screen flashes are capped and spaced at least 0.33 s apart (photosensitivity).
- Test at the lowest and highest graphics quality and on a phone-sized viewport.

## Budgets (per effect, starting points)

| Item | Normal ability | Ultimate |
|---|---|---|
| Particles alive at peak | 150 | 500 |
| Emitters | 6-10 | 15-25 |
| Lights | 1 | 2 |
| Screen effects | Shake only on heavy hits | Shake, flash, bloom pulse |
| Duration | 0.5-1.5 s | 3-10 s |

Run `VfxAudit` on every template: `print(VfxAudit.report(VfxAudit.analyze(VfxAudit.extract(template))))`.

## Many players casting

- Effects from other players can be smaller (fewer emits) than the local player's own.
- Rate-limit cosmetic events per player on the server just like gameplay remotes.
- Measure with several test clients and the MicroProfiler (`roblox-luau-profiler`).
