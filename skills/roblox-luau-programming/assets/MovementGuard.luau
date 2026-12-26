--!strict
-- Server check for speed, teleport, and fly-up cheats, for games that do not use Server Authority.
-- Each character has a distance allowance that refills at a generous running speed and holds about
-- a second of it. Checking single frames instead punishes honest players: positions arrive from a
-- laggy client in bursts, so one frame can hold several frames of movement.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

export type Options = {
	speedTolerance: number, -- multiplier on WalkSpeed; 1.5 is a good start
	storedSeconds: number, -- how much lag to forgive at once; 1 to 1.5
	riseStudsPerSecond: number, -- fastest legitimate climb (jump pads need more); falling is free
	-- Gets one call per pull-back, e.g. Violations.flag(player, "movement").
	onViolation: (player: Player, kind: "speed" | "rise") -> (),
}

export type MovementGuard = {
	-- Call before your own code moves or launches a player: dash, knockback, teleport pad.
	allow: (player: Player, seconds: number) -> (),
	stop: () -> (),
}

type Tracked = {
	character: Model,
	root: BasePart,
	humanoid: Humanoid,
	last: Vector3,
	safe: Vector3, -- last place the player was within the allowance; pull-backs go here
	run: number, -- horizontal studs left
	rise: number, -- upward studs left
	exemptUntil: number,
}

local function start(options: Options): MovementGuard
	const spawnGraceSeconds = 3 -- the engine places a new character after it appears
	local tracked: { [Player]: Tracked } = {}
	local connections: { RBXScriptConnection } = {}

	local function track(player: Player, character: Model)
		local humanoid = character:WaitForChild("Humanoid", 10)
		local root = character:WaitForChild("HumanoidRootPart", 10)
		if player.Character ~= character or not humanoid or not humanoid:IsA("Humanoid") or not root or not root:IsA("BasePart") then
			return
		end
		tracked[player] = {
			character = character,
			root = root,
			humanoid = humanoid,
			last = root.Position,
			safe = root.Position,
			run = 0,
			rise = 0,
			exemptUntil = os.clock() + spawnGraceSeconds,
		}
	end

	local function onPlayer(player: Player)
		connections[#connections + 1] = player.CharacterAdded:Connect(function(character: Model)
			track(player, character)
		end)
		if player.Character then
			track(player, player.Character)
		end
	end

	local function check(player: Player, state: Tracked, dt: number, now: number)
		local position = state.root.Position
		local speed = state.humanoid.WalkSpeed * options.speedTolerance
		local dx, dy, dz = position.X - state.last.X, position.Y - state.last.Y, position.Z - state.last.Z
		state.last = position
		-- Seats and vehicles move players on purpose; guard vehicles by their own speed.
		if now < state.exemptUntil or state.humanoid.SeatPart ~= nil then
			state.run = speed * options.storedSeconds
			state.rise = options.riseStudsPerSecond * options.storedSeconds
			state.safe = position
			return
		end
		state.run = math.min(speed * options.storedSeconds, state.run + speed * dt) - math.sqrt(dx * dx + dz * dz)
		state.rise = math.min(options.riseStudsPerSecond * options.storedSeconds, state.rise + options.riseStudsPerSecond * dt) - math.max(0, dy)
		if state.run >= 0 and state.rise >= 0 then
			state.safe = position
			return
		end
		local kind: "speed" | "rise" = if state.run < 0 then "speed" else "rise"
		state.character:PivotTo(CFrame.new(state.safe))
		state.last = state.safe
		state.run = 0
		state.rise = 0
		options.onViolation(player, kind)
	end

	connections[#connections + 1] = Players.PlayerAdded:Connect(onPlayer)
	connections[#connections + 1] = Players.PlayerRemoving:Connect(function(player: Player)
		tracked[player] = nil
	end)
	for _, player in Players:GetPlayers() do
		task.spawn(onPlayer, player)
	end
	connections[#connections + 1] = RunService.Heartbeat:Connect(function(dt: number)
		local now = os.clock()
		for player, state in tracked do
			if player.Character == state.character and state.humanoid.Health > 0 then
				check(player, state, dt, now)
			end
		end
	end)

	return {
		allow = function(player: Player, seconds: number)
			local state = tracked[player]
			if state then
				state.exemptUntil = math.max(state.exemptUntil, os.clock() + seconds)
			end
		end,
		stop = function()
			for _, connection in connections do
				connection:Disconnect()
			end
			table.clear(tracked)
		end,
	}
end

return table.freeze({ start = start })
