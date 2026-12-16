# Input and characters

Source: Roblox best practices (checked 2026-12-16). Verify property and event names in the Creator Docs before writing setup code; these systems are new and still changing.

## Input Action System

Use it for all gameplay actions. `ContextActionService` is being sunset, and `UserInputService.InputBegan` per-device code is replaced.

- **Structure:** `InputContext` instances in ReplicatedStorage group `InputAction`s; each action has one `InputBinding` per device (keyboard key, gamepad button, touch `UIButton`). A binding with a `KeyCode` ignores its `UIButton`, so give touch its own binding.
- **Handling:** in a client Script, connect the action's `Pressed` (buttons) or `StateChanged`; poll `GetState()` for analog values such as a move stick. Avoid the deprecated `InputAction:Fire()`.
- **Menus and overrides:** enable a higher-`Priority` context with `Sink` that binds the keys you want to block (menu open, typing), instead of unbinding actions.
- **Default controls:** the user enables `Workspace.PlayerScriptsUseInputActionSystem` in Properties; scripts cannot.
- **Security:** input is client-side. The handler sends intent through the remote layer (`roblox-luau-networking` registry); the server validates and decides.

```lua
--!strict
-- Client: StarterPlayerScripts. The InputContext "Combat" with action "Attack" is set up in
-- Studio under ReplicatedStorage, with keyboard, gamepad, and touch bindings.
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Net = require(ReplicatedStorage.Shared.Net)

local combat = ReplicatedStorage:WaitForChild("InputContexts"):WaitForChild("Combat")
local attackAction = combat:WaitForChild("Attack") :: InputAction
local attackRemote = Net.remote("Attack") :: RemoteEvent

attackAction.Pressed:Connect(function()
	attackRemote:FireServer() -- intent only; the server picks the target and the damage
end)
```

## Prompts and layout by input type

Branch UI on `UserInputService.PreferredInput` (`Enum.PreferredInput.KeyboardAndMouse`, `Gamepad`, `Touch`, plus a fallback) and update on `GetPropertyChangedSignal("PreferredInput")`. Do not guess from `TouchEnabled`, `KeyboardEnabled`, or `LastInputType`; they misfire on hybrid devices. Get key labels from `UserInputService:GetStringForKeyCode` / `GetImageForKeyCode`, or `InputAction.PreferredBinding` for actions.

```lua
--!strict
local UserInputService = game:GetService("UserInputService")

local function showPromptFor(kind: Enum.PreferredInput)
	if kind == Enum.PreferredInput.Touch then
		-- show the on-screen button
	elseif kind == Enum.PreferredInput.Gamepad then
		-- show the gamepad glyph
	else
		-- keyboard and mouse, and any future kind
	end
end

showPromptFor(UserInputService.PreferredInput)
UserInputService:GetPropertyChangedSignal("PreferredInput"):Connect(function()
	showPromptFor(UserInputService.PreferredInput)
end)
```

## Characters and movement

- **Character Controller Library** is Roblox's recommended movement system for new games: a Luau controller on `ControllerManager` with configurable abilities (run, jump, climb, swim, sit) and custom abilities (dash) plugged into the same system. The user saves the place, then selects it in Avatar Settings > Movement. Tune it through ability attributes (`AvatarAbilities.getAbilityConfigurationForCharacter`) and controller properties instead of `Humanoid.WalkSpeed`/`JumpPower` tweaks or `ChangeState` hacks. Custom abilities need the AvatarAbilities Studio beta; read its current docs before writing one, and never yield in ability callbacks.
- **Avatar Joint Upgrade:** from February 18, 2027 every R15 avatar uses `AnimationConstraint` and `BallSocketConstraint` joints instead of `Motor6D`. Find joints by class, never `IsA("Motor6D")`; writing `C0`/`C1`/`Part0`/`Part1` errors. Pose with `joint.Transform = offset * joint.Transform` in a client `PreSimulation` handler (skip when `Animator.EvaluationThrottled`), use `IKControl` for look-at, replicate aim as attributes, and set `StarterPlayer.CharacterBreakJointsOnDeath = false` for ragdolls. R6 and saved Motor6D rigs are unchanged.
- **Animation Graphs:** load a graph asset like a clip and drive it with `track:SetParameter(name, value)` (numbers and booleans, at most about 16) instead of blending tracks by hand or switching clips in script state machines. NPC parameters from the server; player parameters from the owning client.
- **Anti-cheat for movement:** prefer Server Authority mode where it fits (see `anti-exploit.md`); a hand-written speed check reading `WalkSpeed` does not match characters driven by the Character Controller Library.
