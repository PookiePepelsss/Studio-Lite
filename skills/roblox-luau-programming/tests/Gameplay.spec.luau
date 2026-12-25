--!strict
local Cleaner = require("./Cleaner")
local Cooldowns = require("./Cooldowns")
local StateMachine = require("./StateMachine")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

describe("Cooldowns", function()
	local function setup(rule: Cooldowns.Rule)
		local clock = { time = 100 }
		local cooldowns = Cooldowns.new({ Dash = rule }, function(): number
			return clock.time
		end)
		return cooldowns, clock
	end

	it("allows one use, then waits", function()
		local cooldowns, clock = setup({ seconds = 2 })
		expect(cooldowns.tryUse("p", "Dash")).toBe(true)
		expect(cooldowns.tryUse("p", "Dash")).toBe(false)
		expect(cooldowns.remaining("p", "Dash")).toBeNear(2)
		clock.time += 1.5
		expect(cooldowns.remaining("p", "Dash")).toBeNear(0.5)
		clock.time += 0.5
		expect(cooldowns.tryUse("p", "Dash")).toBe(true)
	end)

	it("keeps owners separate and forgets them", function()
		local cooldowns = setup({ seconds = 2 })
		cooldowns.tryUse("a", "Dash")
		expect(cooldowns.tryUse("b", "Dash")).toBe(true)
		cooldowns.forget("a")
		expect(cooldowns.tryUse("a", "Dash")).toBe(true)
	end)

	it("refills charges one at a time without losing progress to polling", function()
		local cooldowns, clock = setup({ seconds = 1, charges = 2 })
		expect(cooldowns.tryUse("p", "Dash")).toBe(true)
		expect(cooldowns.tryUse("p", "Dash")).toBe(true)
		expect(cooldowns.tryUse("p", "Dash")).toBe(false)
		for _ = 1, 4 do
			clock.time += 0.25
			cooldowns.remaining("p", "Dash")
		end
		expect(cooldowns.tryUse("p", "Dash")).toBe(true)
		expect(cooldowns.tryUse("p", "Dash")).toBe(false)
	end)

	it("never stores more than the maximum charges", function()
		local cooldowns, clock = setup({ seconds = 1, charges = 2 })
		cooldowns.tryUse("p", "Dash")
		clock.time += 1000
		cooldowns.tryUse("p", "Dash")
		cooldowns.tryUse("p", "Dash")
		expect(cooldowns.tryUse("p", "Dash")).toBe(false)
	end)
end)

describe("StateMachine", function()
	-- Timers fire only when the test says so.
	local function manual()
		local waiting: { [any]: () -> () } = {}
		local scheduler: StateMachine.Scheduler = {
			delay = function(_: number, callback: () -> ()): any
				local handle = {}
				waiting[handle] = callback
				return handle
			end,
			cancel = function(handle: any)
				waiting[handle] = nil
			end,
		}
		local function fire()
			local batch = waiting
			waiting = {}
			for _, callback in batch do
				callback()
			end
		end
		return scheduler, fire
	end

	it("follows allowed transitions only", function()
		local machine = StateMachine.new({ Idle = { to = { "Attack" } }, Attack = { to = { "Idle" } }, Dead = { to = {} } }, "Idle")
		expect(machine.change("Dead")).toBe(false)
		expect(machine.change("Attack")).toBe(true)
		expect(machine.change("Attack")).toBe(false)
		machine.force("Dead")
		expect(machine.get()).toBe("Dead")
		expect(machine.change("Idle")).toBe(false)
	end)

	it("runs each cleanup exactly once, however the state ends", function()
		local scheduler, fire = manual()
		local cleaned = 0
		local states: { [string]: StateMachine.State } = {
			Idle = { to = { "Attack" } },
			Attack = {
				to = { "Idle" },
				after = { seconds = 1, to = "Idle" },
				enter = function()
					return function()
						cleaned += 1
					end
				end,
			},
		}
		local machine = StateMachine.new(states, "Idle", scheduler)
		machine.change("Attack")
		fire()
		expect(machine.get()).toBe("Idle")
		expect(cleaned).toBe(1)
		machine.change("Attack")
		machine.change("Idle")
		fire() -- the cancelled timer must do nothing
		expect(machine.get()).toBe("Idle")
		expect(cleaned).toBe(2)
		machine.change("Attack")
		machine.destroy()
		machine.destroy()
		expect(cleaned).toBe(3)
	end)

	it("handles a state that immediately moves on", function()
		local order: { string } = {}
		local machine: StateMachine.StateMachine
		machine = StateMachine.new({
			A = { to = { "B" } },
			B = {
				to = { "C" },
				enter = function()
					machine.change("C")
					return function()
						order[#order + 1] = "B cleaned"
					end
				end,
			},
			C = { to = {} },
		}, "A")
		machine.change("B")
		expect(machine.get()).toBe("C")
		expect(order).toEqual({ "B cleaned" })
	end)

	it("lets a cleanup redirect to another state without stranding it", function()
		local cleaned: { string } = {}
		local machine: StateMachine.StateMachine
		machine = StateMachine.new({
			Alive = {
				to = { "Stunned" },
				enter = function()
					return function()
						machine.force("Dead")
					end
				end,
			},
			Stunned = { to = {} },
			Dead = {
				to = { "Alive" },
				enter = function()
					return function()
						cleaned[#cleaned + 1] = "Dead"
					end
				end,
			},
		}, "Alive")
		machine.change("Stunned")
		expect(machine.get()).toBe("Dead")
		expect(cleaned).toEqual({})
		machine.change("Alive")
		expect(cleaned).toEqual({ "Dead" })
	end)

	it("cleans up a state whose enter() destroys the machine", function()
		local cleaned = 0
		local machine: StateMachine.StateMachine
		machine = StateMachine.new({
			A = { to = { "B" } },
			B = {
				to = {},
				enter = function()
					machine.destroy()
					return function()
						cleaned += 1
					end
				end,
			},
		}, "A")
		machine.change("B")
		expect(cleaned).toBe(1)
	end)

	it("still changes state when a cleanup errors", function()
		local machine = StateMachine.new({
			A = {
				to = { "B" },
				enter = function()
					return function()
						error("bad cleanup")
					end
				end,
			},
			B = { to = { "A" } },
		}, "A")
		expect(machine.change("B")).toBe(true)
		expect(machine.get()).toBe("B")
	end)

	it("rejects a typo in the graph at startup", function()
		expect(function()
			StateMachine.new({ Idle = { to = { "Atack" } } }, "Idle")
		end).toThrow("unknown state Atack")
	end)
end)

describe("Cleaner", function()
	it("cleans newest first, once, and survives a failing item", function()
		local order: { number } = {}
		local cleaner = Cleaner.new()
		for index = 1, 3 do
			cleaner.add(function()
				order[#order + 1] = index
				if index == 2 then
					error("boom")
				end
			end)
		end
		cleaner.clean()
		cleaner.clean()
		expect(order).toEqual({ 3, 2, 1 })
	end)

	it("cleans nested cleaners", function()
		local done = false
		local outer, inner = Cleaner.new(), Cleaner.new()
		inner.add(function()
			done = true
		end)
		outer.add(inner)
		outer.clean()
		expect(done).toBe(true)
	end)
end)

local result = TestKit.run()
assert(result.failed == 0, `{result.failed} gameplay tests failed`)
