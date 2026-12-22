--!strict
-- Checks an effect template for cost and quality problems. Two halves:
--   VfxAudit.extract(root) reads emitters, beams, trails, and lights in Roblox into a summary.
--   VfxAudit.analyze(summary) checks it (pure Luau, unit-tested outside Roblox).

export type EmitterInfo = {
	path: string,
	parentPath: string,
	enabled: boolean,
	rate: number,
	lifetimeMax: number,
	sizeMax: number,
	transparencyStart: number,
	transparencyEnd: number,
	lightEmission: number,
	lightInfluence: number,
	zOffset: number,
	flipbookFramerateMax: number,
	hasTexture: boolean,
}

export type LightInfo = { path: string, shadows: boolean }

export type Summary = {
	emitters: { EmitterInfo },
	lights: { LightInfo },
	beams: number,
	trails: number,
}

export type Finding = { rule: string, severity: "fix" | "check", message: string }

local function sequenceMax(sequence: NumberSequence): number
	local highest = -math.huge
	for _, keypoint in sequence.Keypoints do
		highest = math.max(highest, keypoint.Value + keypoint.Envelope)
	end
	return highest
end

-- Roblox side.
local function extract(root: Instance): Summary
	local emitters: { EmitterInfo } = {}
	local lights: { LightInfo } = {}
	local beams, trails = 0, 0
	for _, item in root:GetDescendants() do
		if item:IsA("ParticleEmitter") then
			local keypoints = item.Transparency.Keypoints
			emitters[#emitters + 1] = {
				path = item:GetFullName(),
				parentPath = if item.Parent then item.Parent:GetFullName() else "",
				enabled = item.Enabled,
				rate = item.Rate,
				lifetimeMax = item.Lifetime.Max,
				sizeMax = sequenceMax(item.Size),
				transparencyStart = keypoints[1].Value,
				transparencyEnd = keypoints[#keypoints].Value,
				lightEmission = item.LightEmission,
				lightInfluence = item.LightInfluence,
				zOffset = item.ZOffset,
				flipbookFramerateMax = item.FlipbookFramerate.Max,
				hasTexture = item.Texture ~= "",
			}
		elseif item:IsA("Light") then
			lights[#lights + 1] = { path = item:GetFullName(), shadows = item.Shadows }
		elseif item:IsA("Beam") then
			beams += 1
		elseif item:IsA("Trail") then
			trails += 1
		end
	end
	return { emitters = emitters, lights = lights, beams = beams, trails = trails }
end

-- Pure checks. Limits from the Roblox particle docs; budgets are starting points.
local function analyze(summary: Summary): { Finding }
	local findings: { Finding } = {}
	local function add(rule: string, severity: "fix" | "check", message: string)
		findings[#findings + 1] = { rule = rule, severity = severity, message = message }
	end

	local sustained = 0
	local zOffsetsByParent: { [string]: { [number]: number } } = {}
	for _, emitter in summary.emitters do
		if not emitter.hasTexture then
			add("texture", "fix", `{emitter.path} has no texture`)
		end
		if emitter.enabled then
			add("enabled", "check", `{emitter.path} is enabled in the template; bursts should use Emit and sustained layers should be enabled by the timeline`)
		end
		if emitter.rate > 400 then
			add("rate-cap", "fix", `{emitter.path} rate {emitter.rate} is above the 400 per second per emitter limit`)
		elseif emitter.rate > 100 then
			add("rate-mobile", "check", `{emitter.path} rate {emitter.rate} is above the 100 per second mobile limit`)
		end
		if emitter.lifetimeMax > 20 then
			add("lifetime-cap", "fix", `{emitter.path} lifetime {emitter.lifetimeMax} is above the 20 second cap`)
		end
		if emitter.flipbookFramerateMax > 30 then
			add("flipbook", "fix", `{emitter.path} flipbook framerate {emitter.flipbookFramerateMax} is above the 30 fps maximum`)
		end
		if emitter.transparencyEnd < 0.95 then
			add("fade-out", "check", `{emitter.path} does not fade out (ends at transparency {emitter.transparencyEnd}); particles will pop away`)
		end
		if emitter.transparencyStart < 0.3 and emitter.lifetimeMax > 0.25 then
			add("fade-in", "check", `{emitter.path} starts nearly opaque; ramp in over the first 10-20% unless it is a hit flash`)
		end
		if emitter.lightEmission > 0 and emitter.lightInfluence > 0.5 then
			add("glow", "check", `{emitter.path} emits light but is also shaded by scene light; set LightInfluence to 0 for glows`)
		end
		if emitter.sizeMax > 15 and emitter.rate > 20 then
			add("fill-rate", "check", `{emitter.path} pairs size {emitter.sizeMax} with rate {emitter.rate}; large particles are the main GPU cost`)
		end
		sustained += emitter.rate * emitter.lifetimeMax
		local offsets = zOffsetsByParent[emitter.parentPath]
		if not offsets then
			offsets = {}
			zOffsetsByParent[emitter.parentPath] = offsets
		end
		offsets[emitter.zOffset] = (offsets[emitter.zOffset] or 0) + 1
	end

	if sustained > 500 then
		add("budget", "check", string.format("about %.0f particles alive at once from sustained emitters; aim for under 500 per effect", sustained))
	end
	for parentPath, offsets in zOffsetsByParent do
		for zOffset, count in offsets do
			if count >= 3 then
				add("sorting", "check", `{count} emitters under {parentPath} share ZOffset {zOffset}; give layers distinct ZOffsets so they sort consistently`)
			end
		end
	end
	if #summary.lights > 3 then
		add("lights", "check", `{#summary.lights} lights in one effect; one or two short-lived lights read the same and cost less`)
	end
	for _, light in summary.lights do
		if light.shadows then
			add("shadows", "check", `{light.path} casts shadows; effect lights rarely need them`)
		end
	end
	return findings
end

local function report(findings: { Finding }): string
	if #findings == 0 then
		return "no budget or setup problems found; still review it in motion"
	end
	local lines = table.create(#findings) :: { string }
	for index, finding in findings do
		lines[index] = `[{finding.severity}] {finding.rule}: {finding.message}`
	end
	return table.concat(lines, "\n")
end

return table.freeze({ extract = extract, analyze = analyze, report = report })
