--!strict
-- Finds measurable animation faults. Two halves:
--   AnimationLint.extract(sequence) reads a KeyframeSequence in Roblox into a plain summary.
--   AnimationLint.analyze(summary) checks the summary (pure Luau, unit-tested outside Roblox).
-- Findings are prompts to look, not verdicts: confirm each one in preview.

export type KeySample = {
	time: number,
	turnDegrees: number, -- rotation since this joint's previous key (0 for its first key)
	moveStuds: number, -- translation since its previous key
	easing: string, -- Enum.PoseEasingStyle name
}

export type Summary = {
	name: string,
	loop: boolean,
	priority: string, -- Enum.AnimationPriority name
	length: number,
	rootMoved: boolean,
	seamDegrees: { [string]: number }, -- joint -> rotation between first and last key
	joints: { [string]: { KeySample } },
}

export type Finding = { rule: string, severity: "fix" | "check", message: string }

-- Roblox side: collects every keyed (Weight > 0) pose per joint, in time order.
local function extract(sequence: KeyframeSequence): Summary
	type Raw = { time: number, offset: CFrame, easing: string }
	local raw: { [string]: { Raw } } = {}
	local rootMoved = false
	local length = 0
	for _, keyframe in sequence:GetChildren() do
		if keyframe:IsA("Keyframe") then
			length = math.max(length, keyframe.Time)
			for _, pose in keyframe:GetDescendants() do
				if pose:IsA("Pose") and pose.Weight > 0 then
					if pose.Name == "HumanoidRootPart" and pose.CFrame ~= CFrame.identity then
						rootMoved = true
					end
					local list = raw[pose.Name]
					if not list then
						list = {}
						raw[pose.Name] = list
					end
					list[#list + 1] = { time = keyframe.Time, offset = pose.CFrame, easing = pose.EasingStyle.Name }
				end
			end
		end
	end
	local joints: { [string]: { KeySample } } = {}
	local seamDegrees: { [string]: number } = {}
	for jointName, list in raw do
		table.sort(list, function(a: Raw, b: Raw): boolean
			return a.time < b.time
		end)
		local samples = table.create(#list) :: { KeySample }
		for index, entry in list do
			local turn, move = 0, 0
			if index > 1 then
				local delta = list[index - 1].offset:Inverse() * entry.offset
				local _, angle = delta:ToAxisAngle()
				turn, move = math.deg(math.abs(angle)), delta.Position.Magnitude
			end
			samples[index] = { time = entry.time, turnDegrees = turn, moveStuds = move, easing = entry.easing }
		end
		joints[jointName] = samples
		if #list >= 2 then
			local _, seamAngle = (list[1].offset:Inverse() * list[#list].offset):ToAxisAngle()
			seamDegrees[jointName] = math.deg(math.abs(seamAngle))
		end
	end
	return {
		name = sequence.Name,
		loop = sequence.Loop,
		priority = sequence.Priority.Name,
		length = length,
		rootMoved = rootMoved,
		seamDegrees = seamDegrees,
		joints = joints,
	}
end

local function timeSignature(samples: { KeySample }): string
	local parts = table.create(#samples) :: { string }
	for index, sample in samples do
		parts[index] = string.format("%.3f", sample.time)
	end
	return table.concat(parts, ",")
end

local function isActionPriority(priority: string): boolean
	return string.sub(priority, 1, 6) == "Action"
end

-- Pure checks on a summary. Thresholds are starting points from animation practice.
local function analyze(summary: Summary): { Finding }
	local findings: { Finding } = {}
	local function add(rule: string, severity: "fix" | "check", message: string)
		findings[#findings + 1] = { rule = rule, severity = severity, message = message }
	end

	if summary.rootMoved then
		add("root", "fix", "HumanoidRootPart is keyed; keep clips in place and let the controller move the character")
	end

	if summary.loop then
		for jointName, degrees in summary.seamDegrees do
			if degrees > 0.5 then
				add("seam", "fix", string.format("%s differs by %.1f degrees between the first and last key; the loop will hitch", jointName, degrees))
			end
		end
	end

	-- Every multi-key joint keyed on exactly the same frames reads as robotic.
	local signature: string? = nil
	local sameTiming, multiKeyJoints = true, 0
	for _, samples in summary.joints do
		if #samples >= 3 then
			multiKeyJoints += 1
			local this = timeSignature(samples)
			if signature == nil then
				signature = this
			elseif signature ~= this then
				sameTiming = false
			end
		end
	end
	if multiKeyJoints >= 3 and sameTiming then
		add("overlap", "check", "every moving joint keys on the same frames; offset the chain by 1-3 frames (shoulder, then elbow, then hand)")
	end

	local totalKeys, linearKeys = 0, 0
	local fastestSpeed, fastestDuration, fastestBefore = 0, 0, math.huge
	local fastestJoint = ""
	for jointName, samples in summary.joints do
		for index, sample in samples do
			totalKeys += 1
			if sample.easing == "Linear" then
				linearKeys += 1
			end
			if index > 1 then
				local duration = sample.time - samples[index - 1].time
				if duration > 0 then
					local speed = sample.turnDegrees / duration
					if speed > 1800 and sample.turnDegrees > 45 then
						add("pop", "check", string.format("%s turns %.0f degrees in %.2f s near %.2f s; it may pop, add a breakdown on the arc", jointName, sample.turnDegrees, duration, sample.time))
					end
					if speed > fastestSpeed then
						fastestSpeed, fastestDuration, fastestJoint = speed, duration, jointName
						fastestBefore = if index > 2 then samples[index - 1].time - samples[index - 2].time else math.huge
					end
				end
				if sample.turnDegrees < 0.1 and sample.moveStuds < 0.01 and duration > 0.5 then
					add("hold", "check", string.format("%s is frozen for %.2f s before %.2f s; use a moving hold (a degree or two of drift)", jointName, duration, sample.time))
				end
			end
		end
	end

	if totalKeys > 0 and linearKeys / totalKeys > 0.7 then
		add("easing", "check", "most keys use Linear easing; use CubicV2 InOut, and Out into impacts")
	end

	if isActionPriority(summary.priority) and not summary.loop and fastestSpeed > 0 then
		if fastestSpeed < 300 then
			add("floaty", "check", string.format("the fastest motion is %.0f degrees per second; an action this slow can read floaty", fastestSpeed))
		elseif fastestBefore < fastestDuration then
			add("anticipation", "check", string.format("the fastest move (%s, %.2f s) is not preceded by a longer wind-up; lengthen the anticipation", fastestJoint, fastestDuration))
		end
	end

	return findings
end

local function report(findings: { Finding }): string
	if #findings == 0 then
		return "no measurable faults; still review in preview"
	end
	local lines = table.create(#findings) :: { string }
	for index, finding in findings do
		lines[index] = `[{finding.severity}] {finding.rule}: {finding.message}`
	end
	return table.concat(lines, "\n")
end

return table.freeze({ extract = extract, analyze = analyze, report = report })
