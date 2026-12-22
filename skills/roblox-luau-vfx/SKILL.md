---
name: "roblox-luau-vfx"
description: Design and build high-quality Roblox VFX - ability effects, slashes, impacts, explosions, beams, auras, charge-ups, summons, shockwaves, trails, and hit sparks - from ParticleEmitters with flipbooks, Beams, Trails, mesh effects, lights, and screen effects, timed to animation, played on clients with pooling, quality scaling, and performance budgets. Use whenever the user wants VFX, particles, an ability or skill effect, an anime-style or stylized effect, effect timing, camera shake or screen flash, or says an effect looks weak, flat, messy, or laggy, including when they share reference videos or images of effects. Not for texture painting or 3D modeling.
---

# Roblox Luau VFX

Strong effects are designed like animation: a readable shape, a clear sequence (anticipation, build-up, impact, release, dissipation), contrast in value and timing, and layers that each do one job. This skill designs effects that way and builds them with Roblox's real tools within real limits. Code follows `roblox-luau-programming` rules; motion timing follows `roblox-luau-animation`.

## Workflow

1. **Break down the reference or idea** (`references/design.md`): beats with timings, layer stack per beat, palette, shape language, style (stylized anime or realistic). When the user shares a video, extract frames and write this breakdown before building anything.
2. **List the textures and meshes needed** (`references/textures.md`). Never invent asset ids: use the user's assets, assets found with the Studio asset search tools (check they are free to use), or built-in placeholder textures, and say which are placeholders.
3. **Build the template** in ReplicatedStorage (`references/building-blocks.md`): one Folder or Model per effect, Attachments per layer, emitters with `Enabled = false` (bursts use `Emit`), beams, meshes, lights. Name layers clearly (`Core`, `Glow`, `Sparks`, `Smoke`, `Ring`, `Decal`).
4. **Write the timeline** for `assets/VfxTimeline.luau`: what happens at each time, plus camera shake and screen flash on the impact (`assets/CameraShake.luau`, `assets/ScreenFlash.luau`).
5. **Audit** with `assets/VfxAudit.luau` in Studio: particle budget, emission caps, fade-in and fade-out, light emission setup, layer sorting, lights, flipbook limits. Fix what it flags.
6. **Wire it** (`references/runtime.md`): the server sends one small event (effect name, origin, target, server time) through the networking registry; every client plays it; the caster plays it immediately for responsiveness.
7. **Look at it** in a playtest: capture each beat from the player's camera and check it against the "Mistakes that look weird" table in `references/advanced.md`. Fix what looks off before showing it. Then review at full speed, at slow speed (`TimeScale`), at lowest and highest graphics quality, on a light and a dark background, and with several players casting at once.

## Craft rules

1. **Sequence:** anticipation tells players something is coming; the impact is the shortest, brightest beat; dissipation is slower and softer. Timings in `references/design.md`.
2. **Value contrast:** a white-hot core, a saturated mid, darker edges. One dominant hue plus one accent. Glow needs darkness around it to read.
3. **Shape language:** sharp, directional shapes for impacts and slashes; round, swirling shapes for magic and auras; chunky stepped flipbooks for anime style, smooth fades for realistic.
4. **Layer with purpose:** core, glow, energy (streaks or arcs), sparks, smoke or debris, ground mark, shockwave, light, screen effect. Each layer has its own timing; stagger them by a few frames.
5. **Fade in and out:** every particle ramps transparency at both ends unless it must pop (hit flash, single-frame star).
6. **Readability over volume:** effects frame the character and the action, never hide them. Big screen effects are for rare, big moments.
7. **Budget:** particles, overdraw, and lights are the cost. Fewer, better particles beat many small ones.

## References

| Need | Read |
|---|---|
| Beats, timing, layers, color, shape, style; breaking down a reference video | `references/design.md` |
| ParticleEmitter, Beam, Trail, meshes, decals, lights, post effects: properties that matter | `references/building-blocks.md` |
| Flipbooks, texture sources, placeholders, no invented ids | `references/textures.md` |
| Client playback, networking, sync, pooling, quality scaling, culling, budgets | `references/runtime.md` |
| High-end looks: warp, detail and erosion, painted glowing sheets, a table of what makes effects look weird, black hole recipe | `references/advanced.md` |
| Recipes: slash, hit spark, shockwave, ground crack, charge-up, beam, explosion, aura, dash trail, summon | `references/recipes.md` |

Assets:
- `assets/VfxTimeline.luau`: plays an effect template from a timed step list (emit, enable, disable, tween, shake, flash), pooled, auto-cleaned, quality-scaled.
- `assets/CameraShake.luau`: trauma-based shake that decays and respects reduced motion.
- `assets/ScreenFlash.luau`: short color correction and bloom pulse for impacts.
- `assets/ProceduralTextures.luau`: paints 1024 px plasma, shockwave, and ray textures in memory for SurfaceGui sheets.
- `assets/VfxAudit.luau`: budget and quality checker (Studio extractor plus a pure analyzer).
