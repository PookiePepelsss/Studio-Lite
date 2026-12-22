# Building blocks

## ParticleEmitter

| Property | Use |
|---|---|
| `Texture` | PNG with transparency, or grayscale with LightEmission 1 |
| `FlipbookLayout` | None, Grid2x2, Grid4x4, Grid8x8, or Custom (FlipbookSizeX/Y) |
| `FlipbookMode` | Loop, OneShot (plays once over the lifetime; framerate ignored), PingPong, Random |
| `FlipbookFramerate` | Up to 30 fps; low values (8-12) give a stylized stepped look |
| `FlipbookStartRandom` | Random start frame per particle; framerate 0 gives a static random frame (variety from one sheet) |
| `Color`, `Size`, `Transparency` | Sequences over life: grow then shrink, bright then dark, fade in and out |
| `Squash` | Stretch particles into streaks; with VelocityParallel, negative values stretch along the travel direction, positive across it |
| `DetailEnabled`, `WarpEnabled`, `AlphaErosion` | Studio beta: billowing, tearing, dissolving gas from one sprite (`advanced.md`) |
| `Orientation` | FacingCamera, FacingCameraWorldUp, VelocityParallel (streaks along travel), VelocityPerpendicular (rings facing travel) |
| `LightEmission`, `LightInfluence`, `Brightness` | Glow layers: LightEmission 1, LightInfluence 0, Brightness 1-5. Smoke: LightEmission 0, LightInfluence about 1 |
| `ZOffset` | Sort layers that share a position (core in front, smoke behind) |
| `Shape`, `ShapeStyle`, `ShapeInOut`, `ShapePartial` | Emission volume; Disc with Surface and Outward for ground rings of sparks; Inward for gathering energy. Sphere and Cylinder do not display correctly when parented to an Attachment |
| `Speed`, `SpreadAngle`, `Acceleration`, `Drag` | Motion: sparks fast with drag; embers slow with drag and slight upward acceleration; debris with gravity |
| `Rotation`, `RotSpeed` | Variety and spin |
| `LockedToPart` | Particles move with the source (auras, charge-ups) |
| `TimeScale` | Slow-motion previews and hit-stop |
| `Emit(count)` | Bursts; keep templates `Enabled = false` |

Limits: Rate up to 400 per second per emitter (100 on mobile), Lifetime up to 20 s. Large on-screen particles and overlapping transparent layers are the main GPU cost.

## Beam

Connects two Attachments. Use for lasers, slashes drawn as lines, lightning, light shafts, linking threads.

- `Texture`, `TextureMode` (Stretch, Wrap, Static), `TextureLength`, `TextureSpeed`: flowing energy.
- `Width0`, `Width1`: taper; tween widths from 0 to open a beam, to 0 to close it.
- `CurveSize0`, `CurveSize1`, `Segments`: arcs and curved slashes.
- `FaceCamera`: billboard-like beams. When off, the ribbon's width follows the attachment's Y axis.
- `LightEmission`, `LightInfluence`, `Brightness`, `Color`, `Transparency` sequences, `ZOffset`.

## Trail

Ribbon behind a moving attachment pair: weapon swings, dashes, projectiles. `Lifetime` (0.1-0.3 s for swings), `MinLength`, `WidthScale` (taper), `Texture`, `FaceCamera`, `LightEmission`. Enable it only during the active frames of the swing (animation markers).

## Meshes and decals

- **Swirls, crescents, shockwave rings:** MeshParts (or SpecialMesh) with a painted texture, `Neon` or `ForceField` material for glow; tween `Size` (ease Out) and `Transparency` (fade). Rotate via CFrame tweens.
- **Scrolling textures on meshes:** a `Texture` instance on a part face, animated through `OffsetStudsU`/`OffsetStudsV`.
- **Ground marks:** a thin anchored part with a `Decal` on top (cracks, scorch, rune circles); fade the decal's `Transparency` over 1-3 s.
- All effect parts: `Anchored = true`, `CanCollide = false`, `CanQuery = false`, `CanTouch = false`, `CastShadow = false`.

## Lights and screen

- One `PointLight` per impact: Brightness and Range tween up in 0.03 s and down over 0.15-0.3 s. Shadows off.
- `Highlight` on the target for hit flashes (fill white for 0.05-0.1 s).
- Lighting effects on the client (`ScreenFlash.luau`): ColorCorrection and Bloom pulses for big impacts only.
- Camera shake (`CameraShake.luau`): trauma 0.2 light, 0.4 heavy, 0.7 ultimate.

## Sound

Every big effect needs sound synced to its beats: a riser through the build-up, a sharp transient on impact, a tail through dissipation. For new audio use the Audio API (`AudioPlayer` wired to an `AudioEmitter`).
