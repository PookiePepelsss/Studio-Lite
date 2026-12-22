# High-end techniques

Everything here was tested in Studio in December 2026 while building the black hole recipe below. Beta features change: check the property still exists before using it.

## Detail, warp, and alpha erosion on particles (Studio beta)

Turns one smoke sprite into billowing, tearing gas without a flipbook. Enable **File > Beta Features > ParticleEmitter Detail & Warp Effects**. It is a Studio beta, so confirm its release status before promising it in a live game; without it the emitter still shows its plain texture.

| Property | Type | Effect | Good start |
|---|---|---|---|
| `DetailEnabled`, `DetailContent` | bool, Content | Second texture that breaks up the sprite; a default noise is built in | on |
| `DetailSize`, `DetailScrollSpeedX/Y` | NumberSequence | Scale and flow of the detail | 0.8-0.9, 0.1-0.35 |
| `DetailRotation` | NumberRange | Random per particle; hides repetition | 0-360 |
| `WarpEnabled`, `WarpContent` | bool, Content | Distorts the texture (red = X, green = Y, 128 = none); default built in | on |
| `BaseWarpStrength`, `DetailWarpStrength` | NumberSequence | How much edges tear | 1.3-1.8 |
| `AlphaErosion` | NumberSequence | Dissolves from thin areas inward | 0 at birth to 0.5 at death |

- Soft textures vanish early: `smoke_main` with detail was already invisible at a constant erosion of 0.4. Raise erosion only near the end of life.
- Leave all three off on emitters that do not need them; those stay on the cheaper path.

## Painted textures without uploads

`assets/ProceduralTextures.luau` paints 1024 px textures with EditableImage: plasma threads, shockwaves, rays. What renders them:

| Target | Works at runtime |
|---|---|
| `ImageLabel.ImageContent` in a SurfaceGui | Yes. Best choice: `LightInfluence = 0`, `Brightness` 2.5-5 glows through bloom, day or night |
| `Decal.TextureContent` | Yes, but lit by the scene, so it goes dark at night |
| `Decal.EmissiveMaskContent` | No: works in edit mode, errors in a running game (plugin-only) |
| `ParticleEmitter`, `Beam`, `Trail` `TextureContent` | No: assignment succeeds, but a beam draws a white slab and particles draw nothing |

- Assignment without an error does not prove it renders. Look at it in a playtest.
- Six textures (five at 1024 px, one at 512) took about 6 s spread over frames. Preload while the player joins, never on the first cast.
- EditableImages are not saved with the place and need the experience's Mesh/Image API access when published. For a live game, uploading the same images as assets is simpler and also works on particles and beams; ask before uploading to the user's account.

## Glowing sheets

A thin invisible part (0.05 studs) with a SurfaceGui per visible face (Top and Bottom for flat rings, Front for billboards), `CanvasSize` 1024x1024, one full-size ImageLabel.

- **Rings and disks:** tween the part's `Size` outward and `ImageTransparency` to 1.
- **Billboards** (lens halo, rays): set `CFrame.lookAt(origin, camera.CFrame.Position)` every frame in `PreRender`.
- **Jets and light shafts:** turn the sheet around its own axis only: `CFrame.fromMatrix(origin, -axis:Cross(toCamera).Unit, axis)`.
- Stack coplanar sheets about 0.08 studs apart or they flicker.

## Mistakes that look weird

| Looks like | Cause | Fix |
|---|---|---|
| A disk or ring turns into a dashed line | Seen edge-on | Lean it per client so the camera sees 15-25 degrees of its face; re-aim when it spawns |
| A ring sliced off in a straight line | It cuts through the ground | Keep radius x sin(lean) below the height above ground, or use a small camera-facing ring |
| Burst streaks form a ring of dashes | `VelocityParallel` with positive `Squash` stretches across the travel direction | Use negative `Squash` (-1.5 to -2.6) for streaks along it |
| Spiral sparks point the wrong way | Streak direction ignores the spinning parent | Use round `FacingCamera` motes on a `LockedToPart` spinning rim |
| Infall drifts to one side | Disc shape with Inward did not converge on the center | 8 rim attachments that look at the center, `EmissionDirection` Front, small `SpreadAngle` |
| Beam jet looks like floating diamonds | A round glow texture tiled along the beam | One stretched texture that fades only at the tips |
| Curved beam ribbon stands on edge | With `FaceCamera` off, width follows the attachment's Y axis | Point the attachment's X along the path and Y along the width |
| Boxy debris, or debris going backward | Raw blocks; orbit direction not matched to the spin | Small balls heated from dark to amber with thin trails, same direction as the disk |
| Impact is a plain white blob | Bloom, brightness, and exposure all peak together | Keep exposure about 1.3 below normal at the peak and layer brightness under 4 |
| Glow looks washed out in daylight | Nothing dark around it | Tween `Lighting.ExposureCompensation` down 1.5-2 on the client, then restore it |

## Checking effects in Studio

- Emitters the camera cannot see do not simulate. A screenshot tool that jumps the camera for one frame shows no particles: hold the real camera there for a few seconds first (bind it at `RenderPriority.Camera`).
- Capture every beat (open, sustain, peak, half a second after the peak, end), from the player's own camera as well as a hero angle.
- Play it twice, then confirm exposure, field of view, Lighting children, and workspace are back to normal.

## Recipe: black hole ultimate (10 s)

| Time | Beat | Layers |
|---|---|---|
| 0 s | Gather | Star glint, motes and warped gas from a spinning rim, dust off the ground; exposure down 1.7 |
| 1.1 s | Open | Hole scales up with overshoot (0.55 s), shockwave, shake 0.6, field of view +9 |
| 1.6-6 s | Feed | Black Neon ball; three plasma bands spinning at 1.9, 1.05, 0.6; camera-facing lens halo with a thin photon ring; debris on tightening orbits that speeds up, stretches, and heats; low constant shake |
| 6-6.8 s | Collapse | Scale follows 1 - t^3, spin up to 8x, field of view -14, exposure down 3 |
| 6.8-7 s | Hold | Nothing but near-darkness |
| 7 s | Burst | Rays, twin jets, two rings, 70 streaks, 34 warped fire puffs, 90 embers, one bloom peak, shake 1 |
| 7.1-10.4 s | Settle | 18 dark smoke puffs eroding, embers, everything restored |

Continuous motion (orbits, spin, scale) runs from one `PreRender` function of elapsed time; one-off moments are a sorted stage list. `Model:ScaleTo` resizes the hole; keep burst emitters outside that model or their particles shrink too.
