--!strict
--!native
-- Paints VFX textures in memory with EditableImage, so an effect needs no uploaded images.
-- Show them on SurfaceGui ImageLabels: LightInfluence 0 and Brightness above 1 make them glow.
-- ParticleEmitter, Beam and Trail accept the content but do not draw it, and game scripts may
-- not set a decal's EmissiveMaskContent (tested in Studio, December 2026).
-- Painting is spread over frames: call apply() while the player is loading in.
-- The painters below are examples; add one per texture role.

local AssetService = game:GetService("AssetService")

type Pixel = (u: number, v: number) -> (number, number, number, number)
type Painter = { size: number, pixel: Pixel }

local function smooth(low: number, high: number, value: number): number
	local t = math.clamp((value - low) / (high - low), 0, 1)
	return t * t * (3 - 2 * t)
end

-- Layered noise in about [0, 1].
local function layered(x: number, y: number, z: number, octaves: number): number
	local total, weight, amplitude = 0, 0, 1
	for _ = 1, octaves do
		total += amplitude * math.noise(x, y, z)
		weight += amplitude
		amplitude *= 0.5
		x, y, z = x * 2.03 + 17.1, y * 2.03 + 5.3, z * 2.03 + 9.7
	end
	return 0.5 + 0.5 * total / weight
end

-- Plasma color by temperature: violet, red, amber, white-hot. Swap the stops for other palettes.
local function heat(temperature: number): (number, number, number)
	local t = math.clamp(temperature, 0, 1)
	if t < 0.35 then
		local k = t / 0.35
		return 0.32 + 0.6 * k, 0.08 + 0.08 * k, 0.62 - 0.4 * k
	elseif t < 0.68 then
		local k = (t - 0.35) / 0.33
		return 0.92 + 0.08 * k, 0.16 + 0.42 * k, 0.22 - 0.06 * k
	end
	local k = (t - 0.68) / 0.32
	return 1, 0.58 + 0.4 * k, 0.16 + 0.76 * k
end

-- Threads of gas that run along `angle` and vary across `across` (0-1). Noise sampled on a
-- circle repeats seamlessly.
local function threads(angle: number, across: number, count: number, seed: number): number
	local x, y = math.cos(angle), math.sin(angle)
	local bend = (layered(x * 1.1 + seed, y * 1.1, across * 2, 2) - 0.5) * 0.22
	local broad = layered(x * 1.2 + seed, y * 1.2, (across + bend) * count * 0.3, 3)
	local fine = layered(x * 1.8 - seed, y * 1.8, (across + bend) * count, 4)
	local ridge = 1 - math.abs(2 * fine - 1)
	return math.clamp(smooth(0.4, 0.68, broad) * 0.6 + ridge ^ 5 * smooth(0.28, 0.6, broad) * 0.9, 0, 1)
end

-- A band of spiralling plasma: accretion disks, portals, magic circles. Stack two or three
-- bands with different radii and spin the inner ones faster.
local function plasmaBand(inner: number, hot: number, cold: number, count: number, seed: number, haze: number): Painter
	return {
		size = 1024,
		pixel = function(u, v)
			local x, y = 2 * u - 1, 2 * v - 1
			local r = math.sqrt(x * x + y * y)
			if r <= inner or r >= 1 then
				return 0, 0, 0, 0
			end
			local across = (r - inner) / (1 - inner)
			-- The logarithm winds the threads into a spiral.
			local density = threads(math.atan2(y, x) + 2.6 * math.log(r), across, count, seed)
			local envelope = smooth(0, 0.1, across) * (1 - smooth(0.45, 1, across))
			local red, green, blue = heat(hot + (cold - hot) * across ^ 0.8 + density * 0.22 - 0.08)
			return red, green, blue, envelope * math.min(1, haze + density * 1.15)
		end,
	}
end

local painters: { [string]: Painter } = {
	DiskInner = plasmaBand(0.44, 1, 0.66, 13, 3.7, 0.4),
	DiskMiddle = plasmaBand(0.4, 0.8, 0.42, 17, 11.3, 0.16),
	DiskOuter = plasmaBand(0.42, 0.5, 0.05, 21, 23.9, 0.05),

	-- Crisp leading edge with streaks falling away behind it.
	Shockwave = {
		size = 1024,
		pixel = function(u, v)
			local x, y = 2 * u - 1, 2 * v - 1
			local r = math.sqrt(x * x + y * y)
			if r > 0.98 or r < 0.3 then
				return 0, 0, 0, 0
			end
			local streak = layered(x / r * 9, y / r * 9, r * 1.2, 3)
			local edge = smooth(0.88, 0.93, r) * (1 - smooth(0.945, 0.975, r))
			local tail = smooth(0.35 + 0.35 * streak, 0.95, r) ^ 2.2 * smooth(0.35, 0.65, streak) * (1 - smooth(0.93, 0.97, r))
			local red, green, blue = heat(0.25 + 0.75 * math.max(edge, tail * tail))
			return red, green, blue, math.min(1, edge + tail * 0.8)
		end,
	},

	-- Rays bursting from a white center.
	Rays = {
		size = 1024,
		pixel = function(u, v)
			local x, y = 2 * u - 1, 2 * v - 1
			local r = math.sqrt(x * x + y * y)
			if r >= 1 or r == 0 then
				return 1, 1, 1, if r == 0 then 1 else 0
			end
			local reach = layered(x / r * 7 + 3, y / r * 7, 1.5, 3)
			local ray = smooth(0.4, 0.7, reach) * (1 - smooth(0.05, 0.3 + 0.7 * smooth(0.35, 0.72, reach), r))
			local core = math.exp(-r * r * 30)
			local halo = 0.35 * math.exp(-r * r * 7) * (1 - r)
			local red, green, blue = heat(math.max(core, 1 - r * 1.15))
			return red, green, blue, math.min(1, ray + core + halo)
		end,
	},
}

local painted: { [string]: EditableImage } = {}

local function paint(painter: Painter): EditableImage?
	local size = painter.size
	local ok, image = pcall(function()
		return AssetService:CreateEditableImage({ Size = Vector2.new(size, size) })
	end)
	if not ok or not image then
		return nil
	end
	local pixels = buffer.create(size * size * 4)
	local pixel = painter.pixel
	local sliceStart = os.clock()
	for row = 0, size - 1 do
		local v = (row + 0.5) / size
		for column = 0, size - 1 do
			local red, green, blue, alpha = pixel((column + 0.5) / size, v)
			local offset = (row * size + column) * 4
			buffer.writeu8(pixels, offset, math.round(red * 255))
			buffer.writeu8(pixels, offset + 1, math.round(green * 255))
			buffer.writeu8(pixels, offset + 2, math.round(blue * 255))
			buffer.writeu8(pixels, offset + 3, math.round(alpha * 255))
		end
		if os.clock() - sliceStart > 0.007 then
			task.wait()
			sliceStart = os.clock()
		end
	end
	image:WritePixelsBuffer(Vector2.zero, Vector2.new(size, size), pixels)
	return image
end

local ProceduralTextures = {}

-- Paints and assigns the texture named by each ImageLabel's "PaintedTexture" attribute.
-- Yields. Returns false if this client cannot create EditableImages (the images stay empty).
function ProceduralTextures.apply(root: Instance): boolean
	local complete = true
	for _, item in root:GetDescendants() do
		local name = item:GetAttribute("PaintedTexture")
		if type(name) ~= "string" or not item:IsA("ImageLabel") then
			continue
		end
		local painter = painters[name]
		if not painter then
			error(`no painter named "{name}" for {item:GetFullName()}`)
		end
		local image = painted[name] or paint(painter)
		if image then
			painted[name] = image
			item.ImageContent = Content.fromObject(image)
		else
			complete = false
		end
	end
	return complete
end

return table.freeze(ProceduralTextures)
