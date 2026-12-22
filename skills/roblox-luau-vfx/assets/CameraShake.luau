--!strict
-- Trauma-based camera shake (client). Trauma adds up from hits, decays over time, and the
-- shake grows with trauma squared, so small hits are subtle and big ones are violent.
-- Respects the player's reduced-motion setting when the engine exposes it.

local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")

local trauma = 0
local bound = false
local seed = math.random() * 1000

local function reducedMotion(): boolean
	local ok, enabled = pcall(function(): any
		return (GuiService :: any).ReducedMotionEnabled
	end)
	return ok and enabled == true
end

local function step(deltaTime: number)
	if trauma <= 0 then
		RunService:UnbindFromRenderStep("VfxCameraShake")
		bound = false
		return
	end
	local camera = workspace.CurrentCamera
	if camera then
		local shake = trauma * trauma
		local t = os.clock() * 18
		local maxDegrees = 3.5
		local pitch = math.rad(maxDegrees * shake * math.noise(seed, t))
		local yaw = math.rad(maxDegrees * shake * math.noise(seed + 10, t))
		local roll = math.rad(maxDegrees * 0.6 * shake * math.noise(seed + 20, t))
		camera.CFrame *= CFrame.Angles(pitch, yaw, roll)
	end
	trauma = math.max(0, trauma - 1.6 * deltaTime) -- full trauma fades in about 0.6 s
end

local CameraShake = {}

-- amount: 0.2 light hit, 0.4 heavy hit, 0.7 big explosion. Capped at 1.
function CameraShake.add(amount: number)
	local scaled = if reducedMotion() then amount * 0.25 else amount
	trauma = math.min(1, trauma + scaled)
	if not bound then
		bound = true
		RunService:BindToRenderStep("VfxCameraShake", Enum.RenderPriority.Camera.Value + 1, step)
	end
end

function CameraShake.stop()
	trauma = 0
end

return table.freeze(CameraShake)
