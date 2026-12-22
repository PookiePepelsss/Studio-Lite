# Designing an effect

## Beats

| Beat | Job | Normal ability | Ultimate or cinematic |
|---|---|---|---|
| Anticipation | Tell players something is coming; point where it will land | 0.1-0.4 s | 1-2.5 s |
| Build-up | Gather energy: inward motion, growing brightness, rising sound | 0-0.4 s | 1-2 s |
| Compression / hold | A short tight beat: everything pulls in or goes dark | 0-0.1 s | 0.1-0.4 s |
| Impact | The brightest, biggest, shortest beat: flash, shockwave, shake | 0.05-0.15 s | 0.1-0.25 s |
| Release | The energy spreads: streaks, sparks, debris flying out | 0.2-0.6 s | 0.5-1.5 s |
| Dissipation | Slow, soft fade: smoke, embers, ground mark fading | 0.4-1.5 s | 1.5-3 s |

Contrast drives power: a long, quiet build-up and a dark hold make the impact hit harder. A brief darkening of everything except the core right before impact is the cheapest way to make it read as huge.

## Layer stack

Build each beat from layers that each do one job, and stagger their starts by 1-3 frames (0.03-0.1 s):

1. **Core:** small, white-hot, the source. LightEmission 1, LightInfluence 0.
2. **Glow:** large, soft, low opacity around the core; sells brightness.
3. **Energy shapes:** streaks, arcs, swirls, crescents (Beams, VelocityParallel particles, swirl meshes). They carry the direction.
4. **Sparks and stars:** tiny, fast, many directions, short life; Squash or VelocityParallel for streaky sparks.
5. **Smoke or debris:** slower, larger, darker, normal blending (LightEmission 0) so it occludes and gives contrast.
6. **Ground mark:** decal ring or cracks that fade out slowly; anchors the effect in the world.
7. **Shockwave:** an expanding ring mesh or disc particle; ease out on size, fade on transparency.
8. **Light:** one PointLight flash on impact, 0.1-0.3 s.
9. **Screen:** camera shake and a short flash, only for big impacts.

## Color and value

- Pick one dominant hue and one accent (pink with violet, fire orange with deep red, cyan with white).
- Value ramp by layer: core near white, energy saturated, edges and smoke dark. Use ColorSequence: white or pale at birth, full hue mid-life, darker and cooler at death.
- Additive layers (LightEmission 1) only read against darker backgrounds; add a dark smoke or debris layer behind them on bright maps.

## Shape and style

| Style | Looks like | How on Roblox |
|---|---|---|
| Stylized anime (video reference 1) | Hand-painted flipbook flames, crisp shapes, hard edges, chunky dissolve | Painted flipbooks (Grid4x4 or Grid8x8, OneShot), low or stepped framerates, crescent and swirl meshes with painted textures, sharp star sparks, cel-like smoke flipbooks that break apart |
| Energy and bloom (video reference 2) | Glowing lines, bright cores, huge bloom, embers | Beams with thin bright textures, additive particles with LightEmission 1, a dark hold, bloom and color correction pulse, ember particles with long lifetimes and drag |
| Realistic | Soft volumetric smoke, physical debris | Soft smoke flipbooks, normal blending, gravity and drag on debris, few additive layers |

Sharp shapes (triangles, slashes, stars) read as fast and dangerous; round shapes (orbs, swirls, rings) read as magical and controlled.

## Breaking down a reference video

1. Extract frames: a contact sheet at 1-2 fps for the overall sequence, then individual frames around each beat.
2. Write the beat table with times.
3. For each beat, list the layers you can see, their shapes, colors, motion, and how each disappears.
4. Map each layer to a Roblox tool (`building-blocks.md`) and each texture to a source (`textures.md`).
5. Note what Roblox cannot do directly (custom shaders, true distortion) and the substitute (flipbook dissolve, a semi-transparent ForceField mesh).

### Worked example: red energy ultimate (reference 2)

| Time | Beat | Layers |
|---|---|---|
| 0-1 s | Anticipation | Caster pose; a thin glint line draws across the screen (Beam with a tapered bright texture, Width tween from 0, TextureSpeed) |
| 1-4.5 s | Build-up | The line opens into a diamond of red energy around the target (curved Beams between four attachments, flowing textures, glow particles, red point light) |
| 4.5-6.5 s | Compression | Energy collapses into a bright ball in the caster's hand, linked by a thin beam (core and glow particles shrinking, sparks pulled inward with ShapeInOut Inward) |
| 6.5-7 s | Dark hold | Almost everything vanishes; the screen darkens slightly |
| 7-8.5 s | Impact and release | Screen-filling red-orange burst: large additive flipbooks, radial streaks, bloom and flash pulse, heavy shake |
| 8.5-10 s | Dissipation | Embers drift with drag, red haze fades, light falls off |

### Worked example: stylized set (reference 1)

- Green summon: ground cracks decal, rising green flame flipbooks, a vertical light shaft (Beam), smoke wisps, skeleton models rising (animated meshes), then everything burns away into dark smoke.
- Pink beam: a hand-drawn ring flash at the muzzle, a thick beam with a flowing bright texture and a white core, dark purple debris along the path, a chunky smoke flipbook that breaks apart at the end.
- Fire dragon: a crescent mesh with a painted fire texture sweeping around a bright orb with a dark core and ring, ember sparks, debris chunks.
- Water: a fish-shaped painted flipbook leaping, splash flipbooks, ripple rings expanding on the water, a white flash at the center.
- Cartoon hit: a star-shaped flash, orange fire puff flipbook, then cartoon smoke clouds that break into pieces.
- Rainbow spin: swirl ribbon meshes with scrolling rainbow textures spiralling up, star sparks, ground ring with a portal swirl.
