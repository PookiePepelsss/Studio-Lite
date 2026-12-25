--!strict
-- The tools other tests rely on: a fake that is too forgiving hides real bugs.
local MockDataStore = require("./MockDataStore")
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

describe("MockDataStore refuses what a real store cannot keep", function()
	local store = MockDataStore.new() :: any
	local function set(value: any): () -> ()
		return function()
			store:SetAsync("k", value)
		end
	end
	it("NaN, infinity, functions, broken text", function()
		expect(set({ coins = 0 / 0 })).toThrow("NaN")
		expect(set({ coins = math.huge })).toThrow("NaN")
		expect(set({ callback = print })).toThrow("cannot store")
		expect(set("\255")).toThrow("UTF-8")
	end)
	it("mixed tables and numeric ids as keys", function()
		expect(set({ 1, name = "x" })).toThrow("mixed table")
		expect(set({ [12345] = true })).toThrow("tostring(id)")
	end)
	it("but keeps arrays and dictionaries, as copies", function()
		local list = { 1, 2, 3 }
		store:SetAsync("k", { list = list })
		list[1] = 99
		expect(store:GetAsync("k")).toEqual({ list = { 1, 2, 3 } })
	end)
	it("can lose the answer to a write that landed", function()
		store:loseNextResponses(1)
		expect(set({ coins = 5 })).toThrow("the write landed")
		expect(store.data.k).toEqual({ coins = 5 })
	end)
end)

describe("MockRoblox time", function()
	local task = MockRoblox.task
	it("wakes threads in time order without waiting for real", function()
		local order: { string } = {}
		task.delay(300, function()
			order[#order + 1] = "late"
		end)
		task.delay(1, function()
			order[#order + 1] = "early"
		end)
		MockRoblox.advance(301)
		expect(order).toEqual({ "early", "late" })
	end)
	it("never wakes a cancelled thread", function()
		local ran = false
		local thread = task.delay(1, function()
			ran = true
		end)
		task.cancel(thread)
		MockRoblox.advance(2)
		expect(ran).toBe(false)
	end)
	it("cuts off work that is still running after shutdown", function()
		local finished = false
		task.delay(5, function()
			finished = true
		end)
		MockRoblox.shutdown()
		MockRoblox.advance(10)
		expect(finished).toBe(false)
	end)
	it("copies tables sent through a BindableEvent, as Roblox does", function()
		local event = MockRoblox.Instance.new("BindableEvent")
		local original = { coins = 1 }
		event.Event:Connect(function(copy: any)
			copy.coins = 100
		end)
		event:Fire(original)
		expect(original.coins).toBe(1)
	end)
	it("round-trips JSON", function()
		local http = MockRoblox.services.HttpService
		local value = { name = 'a "quoted" name', list = { 1, 2.5, true }, inner = { x = -3 } }
		expect(http:JSONDecode(http:JSONEncode(value))).toEqual(value)
	end)
end)

describe("TestKit nesting", function()
	local calls: { string } = {}
	TestKit.beforeEach(function()
		table.clear(calls)
		calls[1] = "outer"
	end)
	describe("inner", function()
		TestKit.beforeEach(function()
			calls[#calls + 1] = "inner"
		end)
		it("runs outer hooks first", function()
			expect(calls).toEqual({ "outer", "inner" })
		end)
	end)
	it("shows table contents when a comparison fails", function()
		expect(function()
			expect({ a = { 1, 2 } }).toEqual({ a = { 1, 3 } })
		end).toThrow("{ a = { 1, 2 } }")
	end)
end)

if TestKit.run().failed > 0 then
	error("harness tests failed")
end
