# Principles for Roblox animation

Timings are in seconds and in frames at 30 fps (the Animation Editor's default). They are starting points from general animation practice; judge by eye in preview, at full speed and at 0.25 speed.

## The checklist (run it on every clip)

1. **Silhouette:** every key pose reads in solid black from the camera angle players use (usually behind and above). Arms away from the body, clear weapon direction.
2. **Line of action:** one curve runs through the spine; the body commits to it instead of standing straight.
3. **Weight:** the center of mass sits over the support foot or between both feet; hips drop on contact and rise on push-off.
4. **Anticipation:** fast or strong actions start with a smaller move the opposite way.
5. **Timing and spacing:** fewer frames for light or fast things, more for heavy; spacing (how far each frame moves) bunches near poses (ease) and spreads in the middle.
6. **Arcs:** hands, feet, and weapon tips travel on arcs; check by tracing the tip frame by frame.
7. **Overlap and follow-through:** parts further from the root start later and stop later (shoulder, elbow, wrist; hips, chest, head).
8. **Holds:** important poses stay readable for a moment; moving holds (tiny drift) instead of dead stops on long holds.
9. **Settle:** after an impact or a stop, the body overshoots slightly and settles over 0.1-0.3 s.
10. **Contacts:** feet do not slide during contact; landing and hit frames are crisp (ease-out into them, no ease-in).
11. **Loop seam:** first and last poses match exactly and the motion flows through the seam without a hitch.
12. **Root:** in-place clips never move `HumanoidRootPart`; movement comes from the character controller.

## Timing tables

### Attacks

| Phase | Light (dagger, jab) | Medium (sword) | Heavy (hammer, greatsword) |
|---|---|---|---|
| Anticipation (wind-up) | 0.10-0.15 s (3-4 f) | 0.15-0.25 s (5-8 f) | 0.35-0.6 s (10-18 f) |
| Strike (to contact) | 0.05-0.08 s (2 f) | 0.07-0.12 s (2-4 f) | 0.12-0.2 s (4-6 f) |
| Impact hold | 0-0.03 s (0-1 f) | 0.03-0.07 s (1-2 f) | 0.07-0.13 s (2-4 f) |
| Follow-through | 0.1-0.15 s | 0.15-0.25 s | 0.25-0.4 s |
| Recovery to idle | 0.15-0.25 s | 0.2-0.35 s | 0.35-0.6 s |

The strike must be fast relative to the anticipation: that contrast is what makes a hit feel strong. Put a marker on the contact key for effects (sound, sparks, camera shake); the server decides hits on its own timing.

### Locomotion (in place, R15 default proportions)

| Cycle | One full cycle (two steps) | Notes |
|---|---|---|
| Walk | 0.9-1.1 s | Contact, down, passing, up per step; hips lowest just after contact |
| Jog | 0.65-0.8 s | Short flight phase |
| Run | 0.5-0.65 s | Lean forward 10-20 degrees, bigger arm swing, both feet off the ground mid-step |
| Sneak | 1.4-2.0 s | Long holds on contact, low hips |

Foot sliding happens when stride length x steps per second differs from movement speed. Measure the stride in Studio (distance a foot travels during contact) and set playback speed from movement speed: `speed = currentSpeed / authoredSpeed`, or drive it from an Animation Graph parameter.

### Idles, reactions, emotes

| Clip | Length | Notes |
|---|---|---|
| Idle breathing loop | 2-4 s | Chest rises 1-2 degrees, shoulders follow 2-3 frames later, tiny weight shift; never perfectly still |
| Idle fidget (break-up) | 2-5 s | Plays occasionally over the idle |
| Hit reaction | 0.3-0.6 s | Snap away from the hit in 2-3 frames, then recover; direction matters |
| Land (from a jump) | 0.2-0.4 s | Knees and hips absorb on the first 2-3 frames, then rise |
| Death | 0.8-2.0 s | Anticipation of the fall, impact with the floor, small bounce, settle; or ragdoll |
| Emote | 2-8 s | Strong silhouettes; loop if long |

## Easing on Roblox poses

Each `Pose` has `EasingStyle` and `EasingDirection` (`Enum.PoseEasingStyle`: Linear, Constant, Cubic, CubicV2, Elastic, Bounce). Use CubicV2 InOut for most keys, Out into impacts and stops, Linear for constant-speed spins, Constant for stepped (snappy, anime-style) holds. Verify in preview which segment a pose's easing applies to; author the key you care about and watch the transition into and out of it.

## Common faults and fixes

| Looks like | Usually because | Fix |
|---|---|---|
| Floaty | Too many frames on the strike, easing into impacts | Cut strike frames, ease out into the hit, add an impact hold |
| Robotic | All joints key on the same frame, linear interpolation | Offset the chain by 1-3 frames, CubicV2 easing, add breakdowns |
| Stiff | Straight spine, symmetric poses | Line of action, asymmetric arms and legs, weight shift |
| Weak hit | Anticipation too short or strike too slow | Longer wind-up, faster strike, overshoot past the target |
| Popping | Missing breakdowns between far poses, or snapping tracks | Add a breakdown on the arc; use fade times when switching tracks |
| Sliding feet | Stride and speed mismatch | Match playback speed to movement speed |
| Hitch at loop | Last pose differs from first, or motion stops at the seam | Copy the first pose to the end; keep velocity through the seam |
