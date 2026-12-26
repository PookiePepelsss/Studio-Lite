--!strict
local Interpolator = require("./Interpolator")
local Predictor = require("./Predictor")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local function lerp(a: number, b: number, alpha: number): number
	return a + (b - a) * alpha
end

local function near(actual: number?, expected: number)
	assert(actual and math.abs(actual - expected) < 1e-6, `{actual} is not {expected}`)
end

local function track(): Interpolator.Interpolator<number>
	return Interpolator.new({ lerp = lerp, delaySeconds = 0.1, maxExtrapolateSeconds = 0.2 })
end

describe("Interpolator", function()
	it("returns nothing before the first update, and holds a single one", function()
		local motion = track()
		expect(motion.sample(1)).toBeNil()
		motion.push(1, 10)
		expect(motion.sample(5)).toBe(10)
	end)

	it("moves evenly although updates arrive late and out of order", function()
		local motion = track()
		for _, time in { 0, 0.1, 0.05, 0.2, 0.15, 0.3 } do
			motion.push(time, time * 100)
		end
		for step = 0, 30 do
			near(motion.sample(0.1 + step / 100), step)
		end
	end)

	it("carries on briefly without updates, then stops", function()
		local motion = track()
		motion.push(0, 0)
		motion.push(0.1, 10)
		near(motion.sample(0.3), 20)
		near(motion.sample(0.4), 30)
		near(motion.sample(9), 30)
	end)

	it("ignores duplicates and stays small when never sampled", function()
		local motion = track()
		for index = 1, 1000 do
			motion.push(index, index)
			motion.push(index, -1)
		end
		near(motion.sample(1000.1), 1000)
	end)

	it("survives long random streams", function()
		for seed = 1, 200 do
			math.randomseed(seed)
			local motion = track()
			local shown = -math.huge
			for frame = 1, 300 do
				local now = frame / 60
				if math.random() < 0.5 then
					local sentAt = now - math.random() * 0.08
					motion.push(sentAt, sentAt) -- a value of 1 per second
				end
				local value = motion.sample(now)
				assert(value == nil or (value == value and value < now + 0.1), `seed {seed}`)
				shown = value or shown
			end
			assert(shown > 3.5, `seed {seed}: stuck at {shown}`)
		end
	end)
end)

describe("Predictor", function()
	local function add(state: { x: number }, input: number): { x: number }
		return { x = state.x + input }
	end

	it("shows inputs at once and agrees with the server later", function()
		local predictor = Predictor.new({ x = 0 }, add)
		local first = predictor.predict(5) :: number
		predictor.predict(3)
		expect(predictor.get().x).toBe(8)
		predictor.confirm(first, { x = 5 })
		expect(predictor.get().x).toBe(8)
		expect(predictor.pending()).toBe(1)
	end)

	it("corrects a refused input and keeps the later ones", function()
		local predictor = Predictor.new({ x = 0 }, add)
		local first = predictor.predict(100) :: number
		predictor.predict(1)
		predictor.confirm(first, { x = 0 }) -- the server refused the 100
		expect(predictor.get().x).toBe(1)
	end)

	it("ignores answers that arrive out of order", function()
		local predictor = Predictor.new({ x = 0 }, add)
		predictor.predict(1)
		predictor.predict(1)
		predictor.confirm(2, { x = 2 })
		predictor.confirm(1, { x = 1 })
		expect(predictor.get().x).toBe(2)
	end)

	it("stops accepting inputs when the server is silent", function()
		local predictor = Predictor.new({ x = 0 }, add, 3)
		for _ = 1, 3 do
			expect(predictor.predict(1)).toBeTruthy()
		end
		expect(predictor.predict(1)).toBeNil()
		expect(predictor.get().x).toBe(3)
	end)
end)

if TestKit.run().failed > 0 then
	error("Smoothing tests failed")
end
