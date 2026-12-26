# Gameplay systems

Tested building blocks in `assets/`, and how they fit together. Copy the module; do not rewrite it from memory.

| Module | Replaces |
|---|---|
| `Cleaner.luau` | Hand-tracked connection lists; leaks per character, round, or tool |
| `Cooldowns.luau` | `lastUsed[player]` tables, debounce flags; adds charges and UI time remaining |
| `StateMachine.luau` | `isAttacking` / `isStunned` / `canMove` booleans that contradict each other |
| `Hitbox.luau` | `Touched` damage, single `GetPartsInPart` checks, client-reported hits |
| `RateLimiter.luau`, `Violations.luau`, `MovementGuard.luau` | Per-remote debounce tables, strike counters that kick laggy players, per-frame speed checks (`anti-exploit.md`) |
| `Retry.luau` | Hand-written retry loops around `*Async` calls (`networking-security.md`) |
| `SessionStore.luau`, `PlayerData.luau` | Hand-written saving (`datastore-and-saving.md`) |

## An attack, end to end

1. **Client:** the input action checks local state for feel, plays the animation, the effect, and hit stop at once, and fires `Attack` with no arguments that matter.
2. **Server:** the registry rate-limits and validates. The handler asks the character's state machine (`change("Attack")`) and `Cooldowns.tryUse`; either refusing ends it.
3. **Server timing:** wait the weapon's wind-up from the server's own table, check the attacker is still in `Attack`, then `Hitbox.sweep` for the active frames.
4. **Server result:** apply damage, stun the victim's state machine, and broadcast one cosmetic event (victim, hit position, cast time).
5. **Other clients:** play the reaction clip and the effect with `startAt` from the cast time.

```lua
--!strict
-- ServerScriptService/Server/Combat.luau
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Cleaner = require(script.Parent.Cleaner)
local Cooldowns = require(script.Parent.Cooldowns)
local Hitbox = require(script.Parent.Hitbox)
local StateMachine = require(script.Parent.StateMachine)
local Net = require(ReplicatedStorage.Shared.Net)

-- Server-owned numbers. Windup matches the "Hit" marker of the animation clip.
local sword = table.freeze({ windup = 0.24, active = 0.12, damage = 20, stun = 0.35 })
local rules: { [string]: Cooldowns.Rule } = { Attack = { seconds = 0.6 }, Dash = { seconds = 3, charges = 2 } }
local cooldowns = Cooldowns.new(rules) :: Cooldowns.Cooldowns<Player>
local machines: { [Model]: StateMachine.StateMachine } = {}

local function onCharacter(character: Model)
	local cleaner = Cleaner.new()
	cleaner.attach(character)
	local machine = StateMachine.new({
		Free = { to = { "Attack", "Stunned" } },
		Attack = { to = { "Free", "Stunned" }, after = { seconds = 0.6, to = "Free" } },
		Stunned = { to = {}, after = { seconds = sword.stun, to = "Free" } },
	}, "Free")
	machines[character] = machine
	cleaner.add(function()
		machine.destroy()
		machines[character] = nil
	end)
end

local Combat = {}

function Combat.onAttack(player: Player)
	local character = player.Character
	local machine = if character then machines[character] else nil
	if not character or not machine or not machine.can("Attack") or not cooldowns.tryUse(player, "Attack") then
		return
	end
	machine.change("Attack")
	local castTime = workspace:GetServerTimeNow()
	task.wait(sword.windup)
	if machine.get() ~= "Attack" then
		return -- stunned or killed during the wind-up: the hit is cancelled
	end
	Hitbox.sweep(character, {
		size = Vector3.new(6, 5, 6),
		offset = CFrame.new(0, 0, -4),
		seconds = sword.active,
		canHit = function(target: Model): boolean
			return not Hitbox.sameTeam(character, target)
		end,
	}, function(target: Model, humanoid: Humanoid)
		humanoid:TakeDamage(sword.damage)
		local victim = machines[target]
		if victim then
			victim.change("Stunned")
		end
		Net.fireAll("HitLanded", target, castTime)
	end)
end

function Combat.start()
	local function onPlayer(player: Player)
		player.CharacterAdded:Connect(onCharacter)
		if player.Character then
			onCharacter(player.Character)
		end
	end
	Players.PlayerAdded:Connect(onPlayer)
	for _, player in Players:GetPlayers() do
		task.spawn(onPlayer, player)
	end
	Players.PlayerRemoving:Connect(function(player: Player)
		cooldowns.forget(player)
	end)
end

return table.freeze(Combat)
```

## Rules these encode

- **One owner per lifetime.** Whatever a character, round, or tool creates goes into that thing's `Cleaner`. If you cannot say who cleans a connection, it leaks.
- **Check again after every yield.** After `task.wait`, the player may have left, died, been stunned, or started something else. The state machine makes that one comparison.
- **Spend before you act.** `tryUse` checks and spends with no yield between; "check, wait, then set" lets spam through.
- **The server times the hit** from its own weapon table; the animation marker only times cosmetics. Keep the two numbers equal.
- **Sweep, do not poke.** Several samples across the active frames catch fast movement and latency; each target is hit once.

## Rounds and matches

Use one `StateMachine` for the round (`Waiting`, `Intermission`, `Playing`, `Ending`) with `after` timers, and one `Cleaner` per round added in `Playing`'s `enter` and returned as its cleanup. Every spawned map, connection, and timer of the round then disappears when the round ends for any reason, including everyone leaving.

## NPCs

- One loop for all NPCs, not one per NPC: keep them in an array and update a slice per frame. Think at 5-10 Hz, move every frame.
- Distance decides cost: nobody within about 150 studs means no pathfinding and no animation.
- `PathfindingService`: recompute when the target moved more than a few studs or the path reports `Blocked`, never on a fixed fast timer. Follow waypoints by distance, with a time limit per waypoint, because `MoveToFinished` can time out after 8 s.
- States (`Idle`, `Chase`, `Attack`, `Return`) in a `StateMachine`; a leash distance back to the spawn point stops kiting.

## UI code

- One module per screen: it builds or finds its instances once, subscribes to state (`Replicator.client` `observe`), and owns a `Cleaner`. No screen reads another screen's instances.
- Update the one label that changed; never rebuild a list because one entry changed. Reuse rows; give long lists a `UIListLayout` in a `ScrollingFrame` with only the visible rows plus a few.
- Buttons use `Activated` (mouse, touch, gamepad), set a pending state on click, and clear it on the server's answer or after a timeout.
- Prices, ownership, and cooldowns shown are copies for display; the server decides on click.
- Test at phone size, with a gamepad (`GuiService.SelectedObject`), and with long translated text.
