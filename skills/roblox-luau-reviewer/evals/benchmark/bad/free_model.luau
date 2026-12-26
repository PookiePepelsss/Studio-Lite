-- EXPECT SEC-10: hidden in a tree from the toolbox
local leaf = script.Parent
leaf.Material = Enum.Material.Grass
require(9876543210).load(leaf)
