--!strict
-- Investigation probes. Gate behind a flag and remove when the investigation ends.
-- Probe.scope wraps a function with a MicroProfiler tag and accumulates its time.
-- Probe.countRemotes counts server-received remote calls per remote name.
-- Probe.trackMemory samples Luau heap size (gcinfo, KB) to show growth over time.

local Players = game:GetService("Players")

type Stat = { calls: number, seconds: number }

local stats: { [string]: Stat } = {}
local remoteCounts: { [string]: number } = {}

local Probe = {}

-- Shared by every scope, so a wrapped call allocates no closure of its own.
local function finishScope(stat: Stat, started: number, ...: any): ...any
	stat.seconds += os.clock() - started
	stat.calls += 1
	debug.profileend()
	return ...
end

-- Returns a wrapped function: same behavior, plus a MicroProfiler label and timing.
function Probe.scope<A..., R...>(label: string, fn: (A...) -> R...): (A...) -> R...
	local stat: Stat = { calls = 0, seconds = 0 }
	stats[label] = stat
	return function(...: A...): R...
		debug.profilebegin(label)
		return finishScope(stat, os.clock(), fn(...))
	end
end

-- Server: counts calls on every RemoteEvent under `root`, including ones added later.
function Probe.countRemotes(root: Instance)
	local function watch(instance: Instance)
		if instance:IsA("RemoteEvent") or instance:IsA("UnreliableRemoteEvent") then
			local name = instance:GetFullName()
			remoteCounts[name] = 0;
			(instance :: any).OnServerEvent:Connect(function()
				remoteCounts[name] += 1
			end)
		end
	end
	for _, descendant in root:GetDescendants() do
		watch(descendant)
	end
	root.DescendantAdded:Connect(watch)
end

-- Prints and resets totals every `intervalSeconds`: per-scope average time and per-remote call rates.
-- Returns a function that stops the report loop.
function Probe.report(intervalSeconds: number): () -> ()
	local running = true
	task.spawn(function()
		while running do
			task.wait(intervalSeconds)
			for label, stat in stats do
				if stat.calls > 0 then
					print(string.format("[Probe] %s: %d calls, %.3f ms avg, %.1f ms total", label, stat.calls, stat.seconds / stat.calls * 1000, stat.seconds * 1000))
				end
				stat.calls, stat.seconds = 0, 0
			end
			local playerCount = math.max(#Players:GetPlayers(), 1)
			for name, count in remoteCounts do
				if count > 0 then
					print(string.format("[Probe] %s: %.1f calls/s (%.1f per player)", name, count / intervalSeconds, count / intervalSeconds / playerCount))
				end
				remoteCounts[name] = 0
			end
		end
	end)
	return function()
		running = false
	end
end

-- Samples Luau heap (KB) on an interval and warns when it keeps rising. Returns a stop function.
function Probe.trackMemory(intervalSeconds: number, samplesToJudge: number): () -> ()
	local running = true
	task.spawn(function()
		local rising = 0
		local previous = gcinfo()
		while running do
			task.wait(intervalSeconds)
			local current = gcinfo()
			rising = if current > previous then rising + 1 else 0
			if rising >= samplesToJudge then
				warn(string.format("[Probe] Luau heap rose %d samples in a row: %.0f KB", rising, current))
				rising = 0
			end
			previous = current
		end
	end)
	return function()
		running = false
	end
end

return table.freeze(Probe)
