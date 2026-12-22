--!strict
-- Short impact pulse on the client: color correction (brightness, tint) and bloom, eased back
-- to normal. Keep pulses rare and short; repeated bright flashes can hurt players with
-- photosensitivity, so this caps strength and ignores pulses closer than 0.33 s apart.

local Lighting = game:GetService("Lighting")
local TweenService = game:GetService("TweenService")

local correction: ColorCorrectionEffect? = nil
local bloom: BloomEffect? = nil
local lastPulse = -math.huge

local function effects(): (ColorCorrectionEffect, BloomEffect)
	local currentCorrection = correction
	local currentBloom = bloom
	if currentCorrection and currentCorrection.Parent and currentBloom and currentBloom.Parent then
		return currentCorrection, currentBloom
	end
	local newCorrection = Instance.new("ColorCorrectionEffect")
	newCorrection.Name = "VfxFlash"
	newCorrection.Parent = Lighting
	local newBloom = Instance.new("BloomEffect")
	newBloom.Name = "VfxBloom"
	newBloom.Intensity = 0
	newBloom.Size = 24
	newBloom.Threshold = 0.9
	newBloom.Parent = Lighting
	correction, bloom = newCorrection, newBloom
	return newCorrection, newBloom
end

local ScreenFlash = {}

-- strength 0-1 (capped at 0.6), duration in seconds to fade back (0.15-0.5 typical).
function ScreenFlash.pulse(tint: Color3, strength: number, duration: number)
	local now = os.clock()
	if now - lastPulse < 0.33 then
		return
	end
	lastPulse = now
	local amount = math.clamp(strength, 0, 0.6)
	local flash, glow = effects()
	flash.Brightness = amount * 0.5
	flash.Contrast = amount * 0.3
	flash.TintColor = Color3.new(1, 1, 1):Lerp(tint, amount)
	glow.Intensity = amount * 2
	local info = TweenInfo.new(duration, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
	TweenService:Create(flash, info, { Brightness = 0, Contrast = 0, TintColor = Color3.new(1, 1, 1) }):Play()
	TweenService:Create(glow, info, { Intensity = 0 }):Play()
end

return table.freeze(ScreenFlash)
