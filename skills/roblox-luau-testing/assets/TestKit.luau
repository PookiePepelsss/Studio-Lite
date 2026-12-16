--!strict
-- Minimal zero-dependency test runner: describe/it/expect.
-- Runs anywhere Luau runs (Studio, execute_luau, Open Cloud Luau Execution, Lune).
-- Tests may yield; each runs inside pcall, so one failure never stops the suite.
-- Matchers use dot calls: expect(actual).toBe(expected), expect(actual).never.toBe(other).

export type Expectation = {
	toBe: (expected: any) -> (),
	toEqual: (expected: any) -> (),
	toBeNear: (expected: number, tolerance: number?) -> (),
	toBeNil: () -> (),
	toBeTruthy: () -> (),
	toBeType: (typeName: string) -> (),
	toThrow: (pattern: string?) -> (),
	never: Expectation,
}

type TestCase = { name: string, body: () -> () }
type Suite = { name: string, tests: { TestCase }, before: { () -> () }, after: { () -> () } }

export type Result = {
	passed: number,
	failed: number,
	failures: { { name: string, message: string } },
}

local suites: { Suite } = {}
local currentSuite: Suite? = nil

local function format(value: any): string
	if type(value) == "string" then
		return string.format("%q", value)
	end
	return tostring(value)
end

local function deepEqual(a: any, b: any, seen: { [any]: any }): boolean
	if a == b then
		return true
	end
	if type(a) ~= "table" or type(b) ~= "table" then
		return a ~= a and b ~= b -- NaN equals NaN for test purposes
	end
	if seen[a] == b then
		return true
	end
	seen[a] = b
	for key, value in a do
		if not deepEqual(value, b[key], seen) then
			return false
		end
	end
	for key in b do
		if a[key] == nil then
			return false
		end
	end
	return true
end

local function makeExpectation(actual: any, negated: boolean): Expectation
	local function check(ok: boolean, message: string)
		if ok == negated then
			error((if negated then "expected NOT: " else "expected: ") .. message, 3)
		end
	end

	local expectation = {} :: any
	function expectation.toBe(expected: any)
		check(actual == expected, `{format(actual)} to be {format(expected)}`)
	end
	function expectation.toEqual(expected: any)
		check(deepEqual(actual, expected, {}), `{format(actual)} to deep-equal {format(expected)}`)
	end
	function expectation.toBeNear(expected: number, tolerance: number?)
		local within = type(actual) == "number" and math.abs(actual - expected) <= (tolerance or 1e-6)
		check(within, `{format(actual)} to be within {tolerance or 1e-6} of {expected}`)
	end
	function expectation.toBeNil()
		check(actual == nil, `{format(actual)} to be nil`)
	end
	function expectation.toBeTruthy()
		check(not not actual, `{format(actual)} to be truthy`)
	end
	function expectation.toBeType(typeName: string)
		check(typeof(actual) == typeName, `type {typeof(actual)} to be {typeName}`)
	end
	function expectation.toThrow(pattern: string?)
		assert(type(actual) == "function", "toThrow needs a function")
		local ok, err = pcall(actual)
		local matched = not ok and (pattern == nil or string.find(tostring(err), pattern, 1, true) ~= nil)
		check(matched, `function to throw{if pattern then " " .. format(pattern) else ""} (got {if ok then "no error" else tostring(err)})`)
	end
	if not negated then
		expectation.never = makeExpectation(actual, true)
	end
	return expectation :: Expectation
end

local TestKit = {}

function TestKit.expect(actual: any): Expectation
	return makeExpectation(actual, false)
end

function TestKit.describe(name: string, body: () -> ())
	local suite: Suite = { name = name, tests = {}, before = {}, after = {} }
	suites[#suites + 1] = suite
	local previous = currentSuite
	currentSuite = suite
	body()
	currentSuite = previous
end

function TestKit.it(name: string, body: () -> ())
	local suite = currentSuite
	assert(suite, "it() must be called inside describe()")
	suite.tests[#suite.tests + 1] = { name = name, body = body }
end

function TestKit.beforeEach(body: () -> ())
	local suite = currentSuite
	assert(suite, "beforeEach() must be called inside describe()")
	suite.before[#suite.before + 1] = body
end

function TestKit.afterEach(body: () -> ())
	local suite = currentSuite
	assert(suite, "afterEach() must be called inside describe()")
	suite.after[#suite.after + 1] = body
end

-- Runs every registered suite, prints a summary, clears the registry, and returns counts.
function TestKit.run(): Result
	local result: Result = { passed = 0, failed = 0, failures = {} }
	for _, suite in suites do
		for _, test in suite.tests do
			local fullName = `{suite.name} > {test.name}`
			local ok, err = pcall(function()
				for _, hook in suite.before do
					hook()
				end
				test.body()
			end)
			for _, hook in suite.after do
				local hookOk, hookErr = pcall(hook)
				if ok and not hookOk then
					ok, err = false, `afterEach: {hookErr}`
				end
			end
			if ok then
				result.passed += 1
			else
				result.failed += 1
				result.failures[#result.failures + 1] = { name = fullName, message = tostring(err) }
				print(`FAIL {fullName}\n     {err}`)
			end
		end
	end
	table.clear(suites)
	print(`TestKit: {result.passed} passed, {result.failed} failed`)
	return result
end

return table.freeze(TestKit)
