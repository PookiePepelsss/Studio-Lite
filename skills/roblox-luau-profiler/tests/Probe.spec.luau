--!strict
local MockRoblox = require("./MockRoblox")
local Probe = require("./Probe")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

describe("Probe", function()
	it("sees a slow leak under normal garbage-collection sawtooth", function()
		local sample = 0
		local stop = Probe.trackMemory(1, 5, function(): number
			sample += 1
			return 1000 + sample * 10 + sample % 5 * 200 -- collected every fifth sample, rising overall
		end)
		MockRoblox.advance(40)
		stop()
		expect(#MockRoblox.warnings > 0).toBe(true)
	end)

	it("stays quiet when memory only goes up and down", function()
		table.clear(MockRoblox.warnings)
		local sample = 0
		local stop = Probe.trackMemory(1, 5, function(): number
			sample += 1
			return 1000 + sample % 5 * 200
		end)
		MockRoblox.advance(60)
		stop()
		expect(#MockRoblox.warnings).toBe(0)
	end)
end)

if TestKit.run().failed > 0 then
	error("Probe tests failed")
end
