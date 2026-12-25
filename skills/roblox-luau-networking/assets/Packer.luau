--!strict
-- Growable buffer writer and a reader that never errors on bad input, for hot remote payloads.
-- Quantized values cost 1-2 bytes instead of 9. Reading past the end sets `failed` and returns
-- zero, so decode everything, then check `reader.failed` once and reject the payload.

export type Writer = {
	u8: (value: number) -> (),
	u16: (value: number) -> (),
	u32: (value: number) -> (),
	f32: (value: number) -> (),
	varint: (value: number) -> (), -- whole numbers from 0; 1 byte under 128, 2 under 16384
	quantized: (value: number, min: number, max: number) -> (), -- 2 bytes across the range
	angle: (radians: number) -> (), -- 1 byte, about 1.4 degree steps
	flags: (values: { boolean }) -> (), -- up to 8 booleans in 1 byte
	text: (value: string) -> (),
	finish: () -> buffer,
}

export type Reader = {
	failed: boolean,
	u8: () -> number,
	u16: () -> number,
	u32: () -> number,
	f32: () -> number,
	varint: () -> number,
	quantized: (min: number, max: number) -> number,
	angle: () -> number,
	flags: (count: number) -> { boolean },
	text: (maxBytes: number) -> string,
	atEnd: () -> boolean,
}

local function writer(initialBytes: number?): Writer
	local data = buffer.create(initialBytes or 64)
	local cursor = 0

	-- Call before touching `data`: growing replaces the buffer.
	local function reserve(bytes: number): number
		local needed = cursor + bytes
		local size = buffer.len(data)
		if needed > size then
			local grown = buffer.create(math.max(size * 2, needed))
			buffer.copy(grown, 0, data, 0, cursor)
			data = grown
		end
		local offset = cursor
		cursor = needed
		return offset
	end

	local function u8(value: number)
		local offset = reserve(1)
		buffer.writeu8(data, offset, value)
	end
	local function u16(value: number)
		local offset = reserve(2)
		buffer.writeu16(data, offset, value)
	end
	local function varint(value: number)
		assert(value >= 0 and value % 1 == 0 and value < 2 ^ 53, "varint needs a whole number from 0")
		while value >= 128 do
			u8(value % 128 + 128)
			value //= 128
		end
		u8(value)
	end

	return {
		u8 = u8,
		u16 = u16,
		u32 = function(value: number)
			local offset = reserve(4)
			buffer.writeu32(data, offset, value)
		end,
		f32 = function(value: number)
			local offset = reserve(4)
			buffer.writef32(data, offset, value)
		end,
		varint = varint,
		quantized = function(value: number, min: number, max: number)
			local ratio = math.clamp((value - min) / (max - min), 0, 1)
			u16(math.round(ratio * 65535))
		end,
		angle = function(radians: number)
			u8(math.round(radians / (2 * math.pi) * 256) % 256)
		end,
		flags = function(values: { boolean })
			assert(#values <= 8, "flags holds up to 8 booleans")
			local packed = 0
			for index, value in values do
				if value then
					packed += 2 ^ (index - 1)
				end
			end
			u8(packed)
		end,
		text = function(value: string)
			varint(#value)
			local offset = reserve(#value)
			buffer.writestring(data, offset, value)
		end,
		finish = function(): buffer
			local result = buffer.create(cursor)
			buffer.copy(result, 0, data, 0, cursor)
			return result
		end,
	}
end

local function reader(data: buffer): Reader
	local size = buffer.len(data)
	local cursor = 0
	local self = {} :: Reader
	self.failed = false

	-- Returns the offset to read from, or nil (and marks failure) when the data is too short.
	local function take(bytes: number): number?
		if self.failed or cursor + bytes > size then
			self.failed = true
			return nil
		end
		local offset = cursor
		cursor += bytes
		return offset
	end

	function self.u8(): number
		local offset = take(1)
		return if offset then buffer.readu8(data, offset) else 0
	end
	function self.u16(): number
		local offset = take(2)
		return if offset then buffer.readu16(data, offset) else 0
	end
	function self.u32(): number
		local offset = take(4)
		return if offset then buffer.readu32(data, offset) else 0
	end
	function self.f32(): number
		local offset = take(4)
		local value = if offset then buffer.readf32(data, offset) else 0
		if value ~= value or value == math.huge or value == -math.huge then
			self.failed = true -- a client can send NaN and infinity as raw bytes
			return 0
		end
		return value
	end
	function self.varint(): number
		local result, scale = 0, 1
		for _ = 1, 8 do
			local byte = self.u8()
			result += byte % 128 * scale
			if byte < 128 then
				return result
			end
			scale *= 128
		end
		self.failed = true
		return 0
	end
	function self.quantized(min: number, max: number): number
		return min + self.u16() / 65535 * (max - min)
	end
	function self.angle(): number
		return self.u8() / 256 * 2 * math.pi
	end
	function self.flags(count: number): { boolean }
		local packed = self.u8()
		local values: { boolean } = table.create(count, false)
		for index = 1, count do
			values[index] = packed // 2 ^ (index - 1) % 2 == 1
		end
		return values
	end
	function self.text(maxBytes: number): string
		local length = self.varint()
		if length > maxBytes then
			self.failed = true
			return ""
		end
		local offset = take(length)
		return if offset then buffer.readstring(data, offset, length) else ""
	end
	function self.atEnd(): boolean
		return cursor == size
	end
	return self
end

return table.freeze({ writer = writer, reader = reader })
