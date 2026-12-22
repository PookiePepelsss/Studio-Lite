--!strict
-- Plays an effect template on the client from a timed list of steps, with pooling, cleanup,
-- quality scaling, and distance culling. Templates are Models of anchored, non-colliding,
-- non-queryable parts holding Attachments, emitters (Enabled = false), beams, meshes, lights.

local TweenService = game:GetService("TweenService")

local CameraShake = require(script.Parent.CameraShake)
local ScreenFlash = require(script.Parent.ScreenFlash)

export type Step = {
	at: number, -- seconds after play
	action: "emit" | "enable" | "disable" | "tween" | "shake" | "flash",
	target: string?, -- path inside the effect: "Impact/Sparks"
	count: number?, -- emit: particles before quality scaling
	goal: { [string]: any }?, -- tween: tweenable properties only (Size, Transparency, CFrame, Brightness, Width0...)
	time: number?, -- tween or flash duration
	style: Enum.EasingStyle?,
	direction: Enum.EasingDirection?,
	strength: number?, -- shake trauma or flash strength
	color: Color3?, -- flash tint
}

export type Spec = {
	template: Model,
	duration: number, -- until the last particle has faded: last step + longest lifetime
	steps: { Step },
	maxDistance: number?, -- skip entirely beyond this many studs from the camera (default 300)
}

type Live = {
	model: Model,
	tweens: { Tween },
	originals: { [Instance]: { [string]: any } },
	welds: { WeldConstraint },
}

local pools: { [Model]: { Model } } = {}
local container: Folder? = nil

local function effectFolder(): Folder
	local existing = container
	if existing and existing.Parent then
		return existing
	end
	local folder = Instance.new("Folder")
	folder.Name = "VfxLive"
	folder.Parent = workspace
	container = folder
	return folder
end

-- 1.0 at high or automatic quality, down to 0.4 at the lowest manual setting.
local function qualityFactor(): number
	local ok, level = pcall(function(): any
		return UserSettings():GetService("UserGameSettings").SavedQualityLevel
	end)
	if not ok or level == Enum.SavedQualitySetting.Automatic then
		return 1
	end
	local number = tonumber(string.match(level.Name, "%d+")) or 10
	return 0.4 + 0.6 * (number - 1) / 9
end

local function resolve(model: Model, path: string?): Instance?
	if not path then
		return model
	end
	local current: Instance? = model
	for name in string.gmatch(path, "[^/]+") do
		if not current then
			return nil
		end
		current = current:FindFirstChild(name)
	end
	return current
end

-- Beams keep the template's Enabled state: author them closed (Width 0) and tween them open.
local function setEmitting(model: Model, enabled: boolean, clear: boolean)
	for _, item in model:GetDescendants() do
		if item:IsA("ParticleEmitter") or item:IsA("Trail") then
			(item :: any).Enabled = enabled
			if clear and item:IsA("ParticleEmitter") then
				item:Clear()
			end
		end
	end
end

local function acquire(template: Model): Model
	local pool = pools[template]
	if pool and #pool > 0 then
		local model = pool[#pool]
		pool[#pool] = nil
		return model
	end
	local model = template:Clone()
	setEmitting(model, false, true)
	return model
end

local function release(template: Model, live: Live)
	for _, tween in live.tweens do
		tween:Cancel()
	end
	for instance, properties in live.originals do
		for property, value in properties do
			(instance :: any)[property] = value
		end
	end
	for _, weld in live.welds do
		weld:Destroy()
	end
	setEmitting(live.model, false, true)
	live.model.Parent = nil
	local pool = pools[template]
	if not pool then
		pool = {}
		pools[template] = pool
	end
	if #pool < 8 then
		pool[#pool + 1] = live.model
	else
		live.model:Destroy()
	end
end

local function runStep(live: Live, step: Step, quality: number)
	local target = resolve(live.model, step.target)
	if step.action == "shake" then
		CameraShake.add((step.strength or 0.3) * quality)
		return
	elseif step.action == "flash" then
		ScreenFlash.pulse(step.color or Color3.new(1, 1, 1), step.strength or 0.3, step.time or 0.25)
		return
	end
	if not target then
		warn(`[VfxTimeline] no target {step.target}`)
		return
	end
	if step.action == "emit" and target:IsA("ParticleEmitter") then
		target:Emit(math.max(1, math.round((step.count or 10) * quality)))
	elseif step.action == "enable" or step.action == "disable" then
		(target :: any).Enabled = step.action == "enable"
	elseif step.action == "tween" and step.goal then
		local saved = live.originals[target]
		if not saved then
			saved = {}
			live.originals[target] = saved
		end
		for property in step.goal do
			if saved[property] == nil then
				saved[property] = (target :: any)[property]
			end
		end
		local info = TweenInfo.new(step.time or 0.3, step.style or Enum.EasingStyle.Quad, step.direction or Enum.EasingDirection.Out)
		local tween = TweenService:Create(target, info, step.goal)
		live.tweens[#live.tweens + 1] = tween
		tween:Play()
	end
end

local VfxTimeline = {}

-- Plays `spec` at `origin`. With `follow`, the effect is welded to that part (auras, charge-ups).
-- Returns false when culled by distance.
function VfxTimeline.play(spec: Spec, origin: CFrame, follow: BasePart?): boolean
	local camera = workspace.CurrentCamera
	if camera and (camera.CFrame.Position - origin.Position).Magnitude > (spec.maxDistance or 300) then
		return false
	end
	local quality = qualityFactor()
	local model = acquire(spec.template)
	local live: Live = { model = model, tweens = {}, originals = {}, welds = {} }
	model:PivotTo(origin)
	if follow then
		for _, item in model:GetDescendants() do
			if item:IsA("BasePart") then
				local weld = Instance.new("WeldConstraint")
				weld.Part0 = item
				weld.Part1 = follow
				weld.Parent = item
				live.welds[#live.welds + 1] = weld
				live.originals[item] = { Anchored = item.Anchored, Massless = item.Massless }
				item.Massless = true
				item.Anchored = false
			end
		end
	end
	model.Parent = effectFolder()
	for _, step in spec.steps do
		if step.at <= 0 then
			runStep(live, step, quality)
		else
			task.delay(step.at, runStep, live, step, quality)
		end
	end
	task.delay(spec.duration, release, spec.template, live)
	return true
end

return table.freeze(VfxTimeline)
