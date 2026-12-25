--!strict
local FrameStats = require("./FrameStats")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

describe("FrameStats.summarize", function()
	it("reads a steady 60 fps as steady", function()
		local summary = FrameStats.summarize(table.create(600, 1 / 60))
		expect(summary.fpsAverage).toBeNear(60, 0.01)
		expect(summary.fpsLow).toBeNear(60, 0.01)
		expect(summary.hitches).toBe(0)
	end)

	it("exposes stutter that the average hides", function()
		local frames = table.create(600, 1 / 60)
		for index = 1, 12 do
			frames[index * 40] = 0.1
		end
		local summary = FrameStats.summarize(frames)
		expect(summary.fpsAverage > 50).toBe(true)
		expect(summary.hitches).toBe(12)
		expect(summary.fpsLow).toBeNear(10, 0.01)
		expect(summary.p50Ms).toBeNear(1000 / 60, 0.01)
	end)

	it("does not call a steady low frame rate a hitch", function()
		expect(FrameStats.summarize(table.create(100, 1 / 20)).hitches).toBe(0)
	end)

	it("handles one frame", function()
		expect(FrameStats.summarize({ 0.02 }).p99Ms).toBeNear(20, 0.001)
	end)
end)

local result = TestKit.run()
assert(result.failed == 0, `{result.failed} FrameStats tests failed`)
