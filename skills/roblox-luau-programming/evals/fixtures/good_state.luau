--!strict
local trauma = 0
local bound = false
local function add(amount: number)
	trauma = math.min(1, trauma + amount)
	if not bound then
		bound = true
	end
end
return add
