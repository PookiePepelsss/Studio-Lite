--!strict
local bv = Instance.new("BodyVelocity", part)
local t = tick()
spawn(function() end)
delay(1, function() end)
local hit = workspace:FindPartOnRay(ray)
humanoid:LoadAnimation(anim)
part.Touched:connect(function() end)
