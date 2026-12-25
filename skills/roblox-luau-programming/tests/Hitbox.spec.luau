--!strict
-- Hitbox against a fake workspace: positions are plain vectors, and "walls" are listed by hand.
local Hitbox = require("./Hitbox")
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")
local describe, it, expect = TestKit.describe, TestKit.it, TestKit.expect

local world = MockRoblox.workspace :: any
local new = MockRoblox.Instance.new
local inBox: { any } = {}
local inTheWay: { any } = {}

function world:GetPartBoundsInBox(): { any }
	return inBox
end
function world:Raycast(_from: any, _direction: any, params: any): any
	for _, part in inTheWay do
		local ignored = false
		for _, root in params.FilterDescendantsInstances do
			ignored = ignored or part == root or part:IsDescendantOf(root)
		end
		if not ignored then
			return { Instance = part }
		end
	end
	return nil
end

local function character(name: string): (any, any)
	local model, root, humanoid = new("Model"), new("Part"), new("Humanoid")
	model.Name, root.Name, humanoid.Health = name, "HumanoidRootPart", 100
	root.Position = vector.create(0, 0, 0)
	root.CFrame = setmetatable({}, { __mul = function() end })
	function root:IsA(class: string): boolean
		return class == "BasePart"
	end
	root.Parent, humanoid.Parent, model.Parent = model, model, world
	return model, root
end

local options: any = { size = nil, offset = nil, seconds = 0.3, samples = 3 }

local function swing(attacker: any): { string }
	local names: { string } = {}
	MockRoblox.run(function()
		return Hitbox.sweep(attacker, options, function(target: Model)
			names[#names + 1] = target.Name
		end)
	end)
	return names
end

describe("Hitbox", function()
	it("reports each character once", function()
		local attacker = character("Attacker")
		local _, root = character("Target")
		inBox, inTheWay = { root, root }, {}
		expect(swing(attacker)).toEqual({ "Target" })
	end)

	it("does not let another character shield the target", function()
		local attacker = character("Attacker")
		local _, targetRoot = character("Target")
		local _, bystander = character("Bystander")
		inBox, inTheWay = { targetRoot }, { bystander }
		expect(swing(attacker)).toEqual({ "Target" })
	end)

	it("is stopped by a wall", function()
		local attacker = character("Attacker")
		local _, root = character("Target")
		local wall = new("Part")
		wall.Parent = world
		inBox, inTheWay = { root }, { wall }
		expect(swing(attacker)).toEqual({})
	end)

	it("counts a hit on a weapon model the character is holding", function()
		local attacker = character("Attacker")
		local target = character("Target")
		local weapon, blade = new("Model"), new("Part")
		blade.Parent, weapon.Parent = weapon, target
		inBox, inTheWay = { blade }, {}
		expect(swing(attacker)).toEqual({ "Target" })
	end)
end)

if TestKit.run().failed > 0 then
	error("Hitbox tests failed")
end
