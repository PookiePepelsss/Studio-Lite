--!strict
local t = tick()
local hits = workspace:FindPartsInRegion3(region)
humanoid:LoadAnimation(anim)
local mouse = player:GetMouse()
part:Remove()
