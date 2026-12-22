--!strict
-- Unit tests for AnimationLint.analyze (pure). CI copies TestKit and the assets next to this file.
local TestKit = require("./TestKit")
local AnimationLint = require("./AnimationLint")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

type Sample = AnimationLint.KeySample

local function key(time: number, turn: number, easing: string?): Sample
	return { time = time, turnDegrees = turn, moveStuds = 0, easing = easing or "CubicV2" }
end

local function summary(overrides: { [string]: any }): AnimationLint.Summary
	local base: { [string]: any } = {
		name = "Clip",
		loop = false,
		priority = "Action",
		length = 0.8,
		rootMoved = false,
		seamDegrees = {},
		joints = {},
	}
	for field, value in overrides do
		base[field] = value
	end
	return base :: any
end

local function rules(findings: { AnimationLint.Finding }): { [string]: boolean }
	local set: { [string]: boolean } = {}
	for _, finding in findings do
		set[finding.rule] = true
	end
	return set
end

-- A well-made slash: long wind-up, fast strike, chain offset between joints.
local goodSlash = {
	UpperTorso = { key(0, 0), key(0.2, 35), key(0.3, 65), key(0.55, 16), key(0.75, 20) },
	RightUpperArm = { key(0, 0), key(0.23, 110), key(0.32, 120), key(0.58, 30), key(0.78, 25) },
	RightLowerArm = { key(0, 0), key(0.25, 45), key(0.34, 50), key(0.6, 15), key(0.8, 10) },
}

describe("AnimationLint.analyze", function()
	it("passes a clip with anticipation, fast strike, offsets, and easing", function()
		local findings = AnimationLint.analyze(summary({ joints = goodSlash }))
		expect(#findings).toBe(0)
	end)

	it("flags a keyed root", function()
		expect(rules(AnimationLint.analyze(summary({ joints = goodSlash, rootMoved = true }))).root).toBe(true)
	end)

	it("flags a loop seam mismatch, but not a matching seam", function()
		local looping = { loop = true, priority = "Idle", joints = goodSlash }
		looping.seamDegrees = { UpperTorso = 3 }
		expect(rules(AnimationLint.analyze(summary(looping))).seam).toBe(true)
		looping.seamDegrees = { UpperTorso = 0.1 }
		expect(rules(AnimationLint.analyze(summary(looping))).seam).toBeNil()
	end)

	it("flags joints that all key on the same frames", function()
		local together = {
			UpperTorso = { key(0, 0), key(0.2, 30), key(0.3, 60), key(0.6, 20) },
			RightUpperArm = { key(0, 0), key(0.2, 100), key(0.3, 120), key(0.6, 30) },
			RightLowerArm = { key(0, 0), key(0.2, 40), key(0.3, 50), key(0.6, 15) },
		}
		expect(rules(AnimationLint.analyze(summary({ joints = together }))).overlap).toBe(true)
	end)

	it("flags mostly linear easing", function()
		local linear = {
			RightUpperArm = { key(0, 0, "Linear"), key(0.3, 60, "Linear"), key(0.5, 100, "Linear"), key(0.8, 40, "Linear") },
		}
		expect(rules(AnimationLint.analyze(summary({ joints = linear }))).easing).toBe(true)
	end)

	it("flags a big turn in very little time as a possible pop", function()
		local popping = { RightUpperArm = { key(0, 0), key(0.4, 30), key(0.43, 90) } }
		expect(rules(AnimationLint.analyze(summary({ joints = popping }))).pop).toBe(true)
	end)

	it("flags a dead hold", function()
		local frozen = { UpperTorso = { key(0, 0), key(0.2, 20), key(0.9, 0), key(1.1, 20) } }
		expect(rules(AnimationLint.analyze(summary({ joints = frozen, priority = "Idle" }))).hold).toBe(true)
	end)

	it("flags a slow action as floaty", function()
		local slow = { RightUpperArm = { key(0, 0), key(0.5, 60), key(1.0, 60) } }
		expect(rules(AnimationLint.analyze(summary({ joints = slow }))).floaty).toBe(true)
	end)

	it("flags a strike with a wind-up shorter than the strike", function()
		local rushed = { RightUpperArm = { key(0, 0), key(0.05, 20), key(0.15, 120), key(0.5, 40) } }
		expect(rules(AnimationLint.analyze(summary({ joints = rushed }))).anticipation).toBe(true)
	end)

	it("does not judge anticipation or floatiness for loops and idles", function()
		local slow = { UpperTorso = { key(0, 0), key(1.5, 2), key(3, 2) } }
		local findings = rules(AnimationLint.analyze(summary({ joints = slow, loop = true, priority = "Idle" })))
		expect(findings.floaty).toBeNil()
		expect(findings.anticipation).toBeNil()
	end)

	it("reports findings as readable lines", function()
		local text = AnimationLint.report(AnimationLint.analyze(summary({ joints = goodSlash, rootMoved = true })))
		expect(string.find(text, "[fix] root", 1, true) ~= nil).toBe(true)
	end)
end)

local result = TestKit.run()
assert(result.failed == 0, `{result.failed} AnimationLint tests failed`)
