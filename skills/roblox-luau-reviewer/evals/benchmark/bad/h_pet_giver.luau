-- EXPECT SEC-14
local pets = game.ReplicatedStorage.Pets
game.ReplicatedStorage.HatchEgg.OnServerInvoke = function(plr, petName)
	local pet = pets[petName]:Clone()
	pet.Parent = plr.Character
	return true
end
