--!strict
local Census = require("./Census")
local MockRoblox = require("./MockRoblox")
local TestKit = require("./TestKit")

TestKit.describe("Census", function()
	TestKit.it("names the class and place that leak, largest first", function()
		local root = MockRoblox.workspace :: any
		local effects = MockRoblox.Instance.new("Folder")
		effects.Name, effects.Parent = "Effects", root
		local function add(className: string, count: number)
			for _ = 1, count do
				MockRoblox.Instance.new(className).Parent = effects
			end
		end
		add("Part", 5)
		local before = Census.take(root)
		add("Part", 40)
		add("Sound", 12)
		add("Beam", 1)
		local grown = Census.compare(before, Census.take(root), 5)
		TestKit.expect(grown).toEqual({
			{ group = "Part in Workspace.Effects", before = 5, after = 45 },
			{ group = "Sound in Workspace.Effects", before = 0, after = 12 },
		})
	end)
end)

if TestKit.run().failed > 0 then
	error("Census tests failed")
end
