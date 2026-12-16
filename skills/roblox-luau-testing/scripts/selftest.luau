--!strict
-- Proves the harness works: run `luau scripts/selftest.luau` (Luau CLI) or `lune run scripts/selftest.luau`.
-- Expected output ends with "5 passed, 1 failed" and "SELFTEST OK"; the one failure is deliberate.
local TestKit = require("../assets/TestKit")
local Fuzz = require("../assets/Fuzz")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

-- A deliberately weak handler and a validated one, to prove the fuzzer separates them.
local function weakSell(_player: any, count: any)
	return count * 2 + 1
end

local function safeSell(_player: any, ...: unknown)
	if select("#", ...) ~= 1 then
		return
	end
	local count = ...
	if type(count) ~= "number" or count ~= count or count < 1 or count > 99 or count % 1 ~= 0 then
		return
	end
end

describe("matchers", function()
	it("toBe and never", function()
		expect(1).toBe(1)
		expect(1).never.toBe(2)
	end)
	it("toEqual deep and NaN", function()
		expect({ a = { 1, 2 } }).toEqual({ a = { 1, 2 } })
		expect(0 / 0).toEqual(0 / 0)
	end)
	it("toThrow", function()
		expect(function()
			error("boom")
		end).toThrow("boom")
	end)
	it("failing assertion reports (expected to fail)", function()
		expect(1).toBe(2)
	end)
end)

describe("fuzz", function()
	it("finds crashes in an unvalidated handler", function()
		expect(#Fuzz.run(weakSell, {}, 1) > 0).toBe(true)
	end)
	it("finds none in a validated handler", function()
		expect(#Fuzz.run(safeSell, {}, 1)).toBe(0)
	end)
end)

local result = TestKit.run()
assert(result.passed == 5 and result.failed == 1, "selftest counts wrong")
print("SELFTEST OK")
