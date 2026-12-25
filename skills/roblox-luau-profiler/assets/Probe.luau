--!strict
-- Investigation probes. Gate behind a flag and remove when the investigation ends.
-- Probe.scope wraps a function with a MicroProfiler tag and accumulates its time.
-- Probe.countRemotes counts server-received remote calls per remote name.
-- Probe.trackMemory watches the low points of Luau heap size (gcinfo, KB) to find leaks.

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
-- Only for functions that neither yield nor error: both leave the profiler label open.
function Probe.scope<A..., R...>(label: string, fn: (A...) -> R...): (A...) -> R...
	local stat: Stat = stats[label] or { calls = 0, seconds = 0 }
	stats[label] = stat -- two functions may share a label; their time adds up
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

-- Warns when the heap's low points keep rising. The heap normally climbs and drops with garbage
-- collection, so single samples prove nothing; what remains after collection is what leaks.
-- One window is `samplesPerWindow` samples and should span several collections (try 5 s and 12).
-- Returns a stop function.
function Probe.trackMemory(intervalSeconds: number, samplesPerWindow: number, readKilobytes: (() -> number)?): () -> ()
	const windowsToWarn = 3
	const noiseRatio = 1.005 -- under half a percent is noise
	local read = readKilobytes or gcinfo
	local running = true
	task.spawn(function()
		local previousLow = math.huge
		local firstLow = 0
		local rising = 0
		while running do
			local low = math.huge
			for _ = 1, samplesPerWindow do
				task.wait(intervalSeconds)
				low = math.min(low, read())
			end
			if low > previousLow * noiseRatio then
				rising += 1
			else
				rising = 0
				firstLow = low
			end
			previousLow = low
			if running and rising >= windowsToWarn then
				warn(string.format("[Probe] heap low point rose %d windows in a row: %.0f KB to %.0f KB", rising, firstLow, low))
				rising = 0
				firstLow = low
			end
		end
	end)
	return function()
		running = false
	end
end

return table.freeze(Probe)
