--!strict
-- Unit tests for VfxAudit.analyze (pure). CI copies TestKit and the assets next to this file.
local TestKit = require("./TestKit")
local VfxAudit = require("./VfxAudit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local function emitter(overrides: { [string]: any }): VfxAudit.EmitterInfo
	local base: { [string]: any } = {
		path = "Fx.Impact.Sparks",
		parentPath = "Fx.Impact",
		enabled = false,
		rate = 0,
		lifetimeMax = 0.6,
		sizeMax = 2,
		transparencyStart = 1,
		transparencyEnd = 1,
		lightEmission = 1,
		lightInfluence = 0,
		zOffset = 0,
		flipbookFramerateMax = 0,
		hasTexture = true,
	}
	for field, value in overrides do
		base[field] = value
	end
	return base :: any
end

local function rules(summary: VfxAudit.Summary): { [string]: boolean }
	local set: { [string]: boolean } = {}
	for _, finding in VfxAudit.analyze(summary) do
		set[finding.rule] = true
	end
	return set
end

local function only(emitters: { VfxAudit.EmitterInfo }): VfxAudit.Summary
	return { emitters = emitters, lights = {}, beams = 0, trails = 0 }
end

describe("VfxAudit.analyze", function()
	it("passes a well-set-up burst emitter", function()
		expect(#VfxAudit.analyze(only({ emitter({}) }))).toBe(0)
	end)
	it("flags a missing texture and an enabled template emitter", function()
		local found = rules(only({ emitter({ hasTexture = false, enabled = true }) }))
		expect(found.texture).toBe(true)
		expect(found.enabled).toBe(true)
	end)
	it("separates the hard rate cap from the mobile limit", function()
		expect(rules(only({ emitter({ rate = 450 }) }))["rate-cap"]).toBe(true)
		local mobile = rules(only({ emitter({ rate = 150 }) }))
		expect(mobile["rate-mobile"]).toBe(true)
		expect(mobile["rate-cap"]).toBeNil()
	end)
	it("flags flipbooks above 30 fps and lifetimes above 20 s", function()
		local found = rules(only({ emitter({ flipbookFramerateMax = 60, lifetimeMax = 25 }) }))
		expect(found.flipbook).toBe(true)
		expect(found["lifetime-cap"]).toBe(true)
	end)
	it("flags particles that do not fade in or out", function()
		local found = rules(only({ emitter({ transparencyStart = 0, transparencyEnd = 0.2, lifetimeMax = 1 }) }))
		expect(found["fade-in"]).toBe(true)
		expect(found["fade-out"]).toBe(true)
	end)
	it("allows an instant-on hit flash with a short lifetime", function()
		expect(rules(only({ emitter({ transparencyStart = 0, lifetimeMax = 0.15 }) }))["fade-in"]).toBeNil()
	end)
	it("flags glows that scene light shades", function()
		expect(rules(only({ emitter({ lightEmission = 1, lightInfluence = 1 }) })).glow).toBe(true)
	end)
	it("flags big, frequent particles and the overall budget", function()
		local found = rules(only({ emitter({ sizeMax = 30, rate = 50, lifetimeMax = 12 }) }))
		expect(found["fill-rate"]).toBe(true)
		expect(found.budget).toBe(true)
	end)
	it("flags three layers sharing a ZOffset under one attachment", function()
		local found = rules(only({ emitter({ path = "a" }), emitter({ path = "b" }), emitter({ path = "c" }) }))
		expect(found.sorting).toBe(true)
		local spread = rules(only({ emitter({ path = "a", zOffset = 0 }), emitter({ path = "b", zOffset = 0.5 }), emitter({ path = "c", zOffset = 1 }) }))
		expect(spread.sorting).toBeNil()
	end)
	it("flags too many lights and shadow-casting lights", function()
		local summary: VfxAudit.Summary = {
			emitters = {},
			lights = {
				{ path = "l1", shadows = true },
				{ path = "l2", shadows = false },
				{ path = "l3", shadows = false },
				{ path = "l4", shadows = false },
			},
			beams = 0,
			trails = 0,
		}
		local found = rules(summary)
		expect(found.lights).toBe(true)
		expect(found.shadows).toBe(true)
	end)
end)

local result = TestKit.run()
assert(result.failed == 0, `{result.failed} VfxAudit tests failed`)
