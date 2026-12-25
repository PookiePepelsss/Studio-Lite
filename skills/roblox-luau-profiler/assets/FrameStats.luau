--!strict
-- Frame-time distribution over a window: the average hides stutter, percentiles show it.
-- summarize() is pure. record() runs on a client (or on the server for heartbeat time).

export type Summary = {
	frames: number,
	averageMs: number,
	p50Ms: number,
	p95Ms: number,
	p99Ms: number,
	worstMs: number,
	hitches: number, -- frames over twice the median and over 25 ms: what players feel as a stutter
	fpsAverage: number,
	fpsLow: number, -- frames per second during the slowest 1% of frames
}

local FrameStats = {}

function FrameStats.summarize(frameSeconds: { number }): Summary
	local count = #frameSeconds
	assert(count > 0, "FrameStats: no frames recorded")
	local sorted = table.clone(frameSeconds)
	table.sort(sorted)
	local total = 0
	for _, seconds in sorted do
		total += seconds
	end
	local function percentile(fraction: number): number
		return sorted[math.clamp(math.ceil(count * fraction), 1, count)]
	end
	local median = percentile(0.5)
	local hitches = 0
	for _, seconds in sorted do
		if seconds > 0.025 and seconds > median * 2 then
			hitches += 1
		end
	end
	return {
		frames = count,
		averageMs = total / count * 1000,
		p50Ms = median * 1000,
		p95Ms = percentile(0.95) * 1000,
		p99Ms = percentile(0.99) * 1000,
		worstMs = sorted[count] * 1000,
		hitches = hitches,
		fpsAverage = count / total,
		fpsLow = 1 / percentile(0.99),
	}
end

-- Yields for `seconds`, then returns the summary. Stand in the same place and do the same thing
-- for the before and the after run.
function FrameStats.record(seconds: number): Summary
	local RunService = game:GetService("RunService")
	local frames = table.create(math.ceil(seconds * 60)) :: { number }
	local connection = RunService.Heartbeat:Connect(function(deltaTime: number)
		frames[#frames + 1] = deltaTime
	end)
	task.wait(seconds)
	connection:Disconnect()
	return FrameStats.summarize(frames)
end

function FrameStats.format(label: string, summary: Summary): string
	return string.format(
		"%s: %.0f fps avg, %.0f fps 1%% low, p50 %.1f ms, p95 %.1f, p99 %.1f, worst %.1f, %d hitches in %d frames",
		label,
		summary.fpsAverage,
		summary.fpsLow,
		summary.p50Ms,
		summary.p95Ms,
		summary.p99Ms,
		summary.worstMs,
		summary.hitches,
		summary.frames
	)
end

return table.freeze(FrameStats)
