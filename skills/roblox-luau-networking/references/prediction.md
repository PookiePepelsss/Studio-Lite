# Prediction with server authority

Goal: actions feel instant on the client while the server remains the only source of truth.

## Pattern

1. Client assigns a sequence number, plays a cosmetic result immediately (animation, sound, muzzle flash, local cooldown UI), and fires intent with the sequence number.
2. Server validates and decides (hit, damage, cost), then replies with the sequence number and the authoritative outcome.
3. Client confirms or corrects: keep the effect if accepted, roll back the cosmetic (refund cooldown UI, remove a predicted projectile) if rejected.

Predict visuals only. Never predict currency, inventory, damage numbers that matter, or anything another player sees as truth.

## Hit registration

- The client may suggest a target; the server checks distance, line of sight, cooldown, and weapon state from its own positions.
- Allow a latency tolerance (extra reach of a few studs) rather than rewinding the world; rewinding (lag compensation) needs stored position history per entity and is easy to abuse. If you add it, cap the rewind window and use server-recorded history only.

## Movement

With Server Authority enabled (`Workspace.AuthorityMode = Server`), the engine predicts and reconciles default character movement for you; check its current docs and prefer it for new games. Without it, Roblox replicates character movement from the owning client. Keep server-side sanity checks (speed, teleport distance) from `roblox-luau-programming` `anti-exploit.md`, and own physics on the server for anything that scores.

## Reconciliation of predicted state

`assets/Predictor.luau`: the client applies each input at once and sends it with its sequence number; the server runs the same `step` and answers with the last number it handled plus its state; the client replays only the inputs still waiting. A refused input disappears and later ones stay.

```lua
--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Net = require(ReplicatedStorage.Shared.Net)
local Predictor = require(ReplicatedStorage.Shared.Predictor)

type State = { ammo: number }

-- In a shared module, so both sides use the same rules. Returns a new table every time.
local function step(state: State, shots: number): State
	return { ammo = math.max(0, state.ammo - shots) }
end

local ammo = Predictor.new({ ammo = 30 }, step)
local fire = Net.remote("Fire") :: RemoteEvent
local answered = Net.remote("AmmoState") :: RemoteEvent

local function shoot()
	local sequence = ammo.predict(1)
	if sequence then
		fire:FireServer(sequence) -- the effect plays now; the counter shows ammo.get().ammo
	end
end

answered.OnClientEvent:Connect(function(sequence: number, serverState: State)
	ammo.confirm(sequence, serverState)
end)

return shoot
```

The server treats the sequence number as untrusted: accept only whole numbers above the last one it saw from that player.

## Smooth motion from unreliable updates

`assets/Interpolator.luau` turns uneven, missing, or reordered updates into even motion, by showing things a fixed moment in the past.

```lua
--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local Interpolator = require(ReplicatedStorage.Shared.Interpolator)
local Net = require(ReplicatedStorage.Shared.Net)

local function show(part: BasePart, remoteName: string): RBXScriptConnection
	local motion = Interpolator.new({
		lerp = function(from: CFrame, to: CFrame, alpha: number): CFrame
			return from:Lerp(to, alpha)
		end,
		delaySeconds = 0.1, -- for about 20 updates a second
		maxExtrapolateSeconds = 0.15,
	})
	local updates = Net.remote(remoteName) :: UnreliableRemoteEvent
	updates.OnClientEvent:Connect(function(sentAt: number, frame: CFrame)
		motion.push(sentAt, frame) -- sentAt: workspace:GetServerTimeNow() on the server
	end)
	return RunService.PreRender:Connect(function()
		local frame = motion.sample(workspace:GetServerTimeNow())
		if frame then
			part.CFrame = frame
		end
	end)
end

return show
```

Call `clear()` after a teleport. Players and unanchored parts do not need this: the engine already smooths them.
