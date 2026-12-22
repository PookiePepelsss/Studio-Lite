# Runtime

## Loading and playing

- Load on the `Animator` under the `Humanoid` (characters) or `AnimationController` (non-humanoid rigs). `Humanoid:LoadAnimation` is deprecated.
- Load each animation once per character and cache the track (`assets/AnimationPlayer.luau`); calling `LoadAnimation` on every use leaks tracks.
- `track:Play(fadeTime, weight, speed)`: fade 0.1-0.3 s for most switches, 0 only for frame-exact starts; speed scales playback (use for locomotion speed matching, not to fix bad timing).
- `track:Stop(fadeTime)` and destroy tracks with the character (`AnimationPlayer.destroy`, also hooked to `Animator.Destroying`).

## Priority

`Core < Idle < Movement < Action < Action2 < Action3 < Action4`. Higher priority overrides lower on the joints it animates. Idles at Idle, locomotion at Movement, attacks and emotes at Action or above, layered upper-body actions at Action2+ so they override locomotion on the arms only. Set priority in the clip; override at runtime with `track.Priority` only when needed.

## Markers and events

- Add `KeyframeMarker`s at meaningful keys (Hit, FootstepL, FootstepR, Release) and listen with `track:GetMarkerReachedSignal(name)`.
- Markers drive effects (sound, particles, camera shake), never authority: the server decides hits and damage on its own timing and validation.
- `track.Stopped` and `track.Ended` mark the end; do not chain with `task.wait(track.Length)`.

## Who plays what

| Character | Plays animations on | Why |
|---|---|---|
| Local player | Owning client | Replicates automatically; responsive |
| NPC with gameplay meaning | Server | Everyone sees the same state |
| Cosmetic crowd NPCs | Each client, with client-created Animators | Saves server and network cost |
| Under Server Authority mode | Server and client both, per its docs | Prediction and rollback |

## Animation Graphs

For locomotion and any state switching, prefer an Animation Graph built in the Graph Editor (Avatar tab): Blend1D/Blend2D nodes, Select nodes, State Machines with transitions, and Expressions. Scripts load the graph like a clip and only set parameters:

```lua
--!strict
local RunService = game:GetService("RunService")

local function driveLocomotion(track: AnimationTrack, root: BasePart)
	return RunService.PreSimulation:Connect(function()
		track:SetParameter("Speed", root.AssemblyLinearVelocity.Magnitude)
	end)
end

return table.freeze({ driveLocomotion = driveLocomotion })
```

- Number and boolean parameters, about 16 at most; give the user the exact parameter names to create.
- Transition easing in graphs currently supports Linear and CubicV2.
- Do not rebuild graph logic in scripts with `AdjustWeight` or by switching tracks.

### Editing an existing graph from code

Graphs are instances: an `AnimationGraphDefinition` containing `AnimationNodeDefinition`s (each with a `NodeId`, a `NodeType`, and ordered input pins managed with `AddInputPin`, `RemoveInputPin`, `GetOrderedInputPinNames`, `SetOrderedInputPinNames`) wired through `ObjectValue` children named after the pins, plus `AnimationValueNodeDefinition`s for values. Changing a node's `NodeType` resets its pins.

1. Run `assets/GraphInspector.luau` on the graph and read the dump: node types, pins, wires, attributes.
2. Edit by copying what exists (clone a Clip node and change its animation, add a pin and an `ObjectValue` wire named like the others). Do not invent attribute names the dump does not show.
3. Re-run the inspector, open the graph in the Graph Editor, and preview before publishing.

For new graphs, the Graph Editor is the reliable path; give the user the node layout and parameter names.

## Procedural layers

- **Look-at, aim, foot placement:** `IKControl` on the character.
- **Additive pose offsets** (recoil, lean, head tracking): set `joint.Transform = offset * joint.Transform` in a client `PreSimulation` handler, skipping when `Animator.EvaluationThrottled`. From February 18, 2027 R15 joints are `AnimationConstraint`s; find joints by class and never write `Motor6D` `C0`/`C1`.
- **Objects** (doors, chests, platforms): tween or animate on the client for visuals; the server owns the state (open or closed) and replicates it as an attribute.

## Performance

- Fewer simultaneous tracks per character; stop what is not visible.
- Many NPCs: animate on clients near the player only, and let `Animator.EvaluationThrottled` work.
- Do not load or play tracks inside per-frame loops.
