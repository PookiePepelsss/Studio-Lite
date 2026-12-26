--!strict
local function onDied(victim: Player, killer: Player?)
	local data = killer and Data.get(killer)
	if data then
		data.kills += 1
		data.streak += 1
	end
	print(victim.Name .. " died")
end
return onDied
