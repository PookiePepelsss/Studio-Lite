---
name: roblox-luau-animation
description: Create and use high-quality Roblox animations - character, NPC, tool, and object motion that reads clearly and feels good. Covers animation craft (posing, timing, anticipation, follow-through, arcs, easing, loops), authoring clips with generate_animation, the Animation Editor, or code-built KeyframeSequences, and runtime use with Animator, priorities, fades, markers, Animation Graphs and SetParameter, IKControl, and AnimationConstraint joints. Use whenever the user wants an animation made, improved, retimed, or played - attacks, emotes, idles, walk or run cycles, hit reactions, deaths, tool swings, door or chest motion - or says an animation looks stiff, floaty, robotic, or janky. Not for rigging or modeling.
---

# Roblox Luau Animation

Good animation is readable poses, deliberate timing, and motion that obeys weight. This skill makes clips that look intentional, then plays them correctly in game. Code follows `roblox-luau-programming` rules (`--!strict`, current APIs, server authority).

## Choose how to author

| Situation | Method |
|---|---|
| Full-body character motion from a description (dance, emote, attack, walk style) | `generate_animation` (Studio MCP tool) with a prompt written per `references/authoring.md`, then polish |
| Precise, simple, or mechanical motion (tool swing, recoil, chest lid, idle breathing, procedural poses) | Code-built `KeyframeSequence` with `assets/KeyframeBuilder.luau`, starting from `assets/Poses.luau` (R15 or R6) |
| The same motion for the other hand or side | `KeyframeBuilder.mirror` on the clip table |
| Hero animation that must be perfect, or edits to an existing clip | The user in the Animation Editor; give them a pose-and-timing plan (below) |
| Locomotion and state switching (idle, walk, run, jump, fall, land) | An Animation Graph the user builds in the Graph Editor; scripts only set parameters |
| Aim, look-at, foot placement, recoil on top of a clip | Procedural layer: `IKControl`, `AnimationConstraint.Transform` in client `PreSimulation` |

Never edit the user's live place to test. Build and preview in a test place or in `ServerStorage` of a place the user says is safe.

## Craft rules (what makes it look good)

Read `references/principles.md` before authoring anything by hand. The short version:

1. **Pose first.** Every key pose has a clear silhouette and a line of action; weight sits over the support foot.
2. **Time for weight.** Light things move fast and settle fast; heavy things build up slowly and overshoot less. Use the timing tables in `principles.md`.
3. **Anticipate and recover.** Fast actions get a short wind-up in the opposite direction and a recovery or settle after. Impacts hold a frame or two.
4. **Offset the chain.** Joints further from the root lag behind (shoulder, then elbow, then hand) by 1-3 frames at 30 fps. No two limbs hit their pose on the same frame unless the action demands it.
5. **Ease almost everything.** Ease in and out on holds and changes of direction; linear or ease-out only into impacts. Movement follows arcs, never straight lines between far-apart poses.
6. **Loops are seamless.** First and last poses are identical, velocity carries across the seam, and locomotion stride matches movement speed so feet do not slide.
7. **Don't move the root for in-place clips.** Locomotion and idles stay on the spot; the character controller moves the character.

## Workflow

1. **Plan:** write the pose list with timings (keys, breakdowns, holds) and what each pose communicates. For the user, this plan is the deliverable when they author in the Animation Editor.
2. **Author** with the chosen method.
3. **Preview** in Studio: `KeyframeSequenceProvider:RegisterKeyframeSequence` (Studio-only temporary id) on a test rig. Watch at full speed and at 0.25 speed.
4. **Check and polish:** run `assets/AnimationLint.luau` on the clip in Studio (`AnimationLint.report(AnimationLint.analyze(AnimationLint.extract(sequence)))`). It flags a moving root, loop seams, joints keyed on identical frames, mostly linear easing, likely pops, dead holds, floaty actions, and missing anticipation. Fix what it finds, then do the eye pass with the checklist in `references/principles.md`. Run it on generated and user clips too, not only your own.
5. **Publish:** the user publishes from the Animation Clip Editor (or the generation result); never rely on temporary ids in a live game.
6. **Wire it up** with `assets/AnimationPlayer.luau` or an Animation Graph (`references/runtime.md`): right priority, fade times, markers for gameplay timing, cached tracks, correct side (client or server).

## Runtime rules

- Load on the `Animator` (under `Humanoid` or `AnimationController`), never `Humanoid:LoadAnimation`. Load once per character and cache the tracks.
- Player characters animate from the owning client (it replicates); NPCs from the server, or from clients only when purely cosmetic.
- Gameplay timing (hit frames, footsteps) uses animation markers for effects only. The server decides hits on its own timing; a marker is never authority.
- Pick priorities on purpose (Core < Idle < Movement < Action < Action2 < Action3 < Action4) and fade between tracks (0.1-0.3 s typical) instead of snapping.
- Prefer Animation Graphs over scripted state machines and `AdjustWeight` blending; drive them with `track:SetParameter` (numbers and booleans, about 16 at most).
- R15 avatars switch to `AnimationConstraint` joints on February 18, 2027: never write `Motor6D` `C0`/`C1` for poses.

## References

| Need | Read |
|---|---|
| Principles, timing tables, polish checklist | `references/principles.md` |
| generate_animation prompts, Animation Editor plans, code-built clips, R15 hierarchy, preview, publishing | `references/authoring.md` |
| Animator, priorities, fades, markers, caching, replication, graphs, procedural layers | `references/runtime.md` |
| Recipes: idle, walk/run, attack combo, hit react, death, emote, tool swing, objects | `references/recipes.md` |
| Editing an existing Animation Graph from code | `references/runtime.md` (Animation Graphs) and `assets/GraphInspector.luau` |

Assets:
- `assets/KeyframeBuilder.luau`: build R15 or R6 clips from pose tables, retime, mirror left/right, layer offsets, preview.
- `assets/Poses.luau`: starting poses (ready, guard, crouch, sprint lean, hit, cheer), blending, and the joint axis convention.
- `assets/AnimationLint.luau`: measurable fault checker (Studio extractor plus a pure analyzer).
- `assets/AnimationPlayer.luau`: cached tracks, fades, markers, cleanup.
- `assets/GraphInspector.luau`: read-only dump of an Animation Graph before editing it from code.
