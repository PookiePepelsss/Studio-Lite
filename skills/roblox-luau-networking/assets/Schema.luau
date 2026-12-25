--!strict
-- Argument validators for remote payloads. Every value from a client is `unknown`
-- until one of these says otherwise. All validators are pure and never error.

export type Validator = (value: unknown) -> boolean

local Schema = {}

local function isFinite(value: number): boolean
	return value == value and value ~= math.huge and value ~= -math.huge
end

function Schema.number(min: number, max: number): Validator
	return function(value: unknown): boolean
		return type(value) == "number" and isFinite(value) and value >= min and value <= max
	end
end

function Schema.integer(min: number, max: number): Validator
	return function(value: unknown): boolean
		return type(value) == "number" and isFinite(value) and value % 1 == 0 and value >= min and value <= max
	end
end

function Schema.boolean(): Validator
	return function(value: unknown): boolean
		return type(value) == "boolean"
	end
end

-- Byte length cap plus valid UTF-8, so a client cannot send megabyte strings or broken text.
function Schema.text(maxBytes: number): Validator
	return function(value: unknown): boolean
		return type(value) == "string" and #value <= maxBytes and utf8.len(value) ~= nil
	end
end

-- One of a fixed set of strings, for item ids, actions, slot names.
function Schema.oneOf(options: { string }): Validator
	local allowed: { [string]: boolean } = {}
	for _, option in options do
		allowed[option] = true
	end
	return function(value: unknown): boolean
		return type(value) == "string" and allowed[value] == true
	end
end

-- A real instance of the expected class that is still in the game.
function Schema.instance(className: string): Validator
	return function(value: unknown): boolean
		return typeof(value) == "Instance" and value:IsA(className) and value:IsDescendantOf(game)
	end
end

function Schema.vector3(maxMagnitude: number): Validator
	return function(value: unknown): boolean
		if typeof(value) ~= "Vector3" then
			return false
		end
		return isFinite(value.X) and isFinite(value.Y) and isFinite(value.Z) and value.Magnitude <= maxMagnitude
	end
end

-- Finite position within range and a real rotation: a client can send a CFrame whose axes are
-- stretched or NaN, which corrupts anything it is applied to.
function Schema.cframe(maxMagnitude: number): Validator
	return function(value: unknown): boolean
		if typeof(value) ~= "CFrame" then
			return false
		end
		local frame = value
		if not isFinite(frame.Position.Magnitude) or frame.Position.Magnitude > maxMagnitude then
			return false
		end
		local right, up, back = frame.XVector, frame.YVector, frame.ZVector
		local function isUnit(axis: Vector3): boolean
			return math.abs(axis.Magnitude - 1) < 0.01
		end
		-- Comparisons with NaN are false, so NaN axes fail here too.
		return isUnit(right) and isUnit(up) and isUnit(back) and math.abs(right:Dot(up)) < 0.01 and right:Cross(up):Dot(back) > 0.98
	end
end

-- A buffer of an exact or bounded length. Check decoded values separately.
function Schema.buffer(minBytes: number, maxBytes: number): Validator
	return function(value: unknown): boolean
		if type(value) ~= "buffer" then
			return false
		end
		local length = buffer.len(value)
		return length >= minBytes and length <= maxBytes
	end
end

-- An item of one Enum, e.g. Schema.enum(Enum.KeyCode).
function Schema.enum(expected: Enum): Validator
	return function(value: unknown): boolean
		return typeof(value) == "EnumItem" and value.EnumType == expected
	end
end

-- A dictionary with validated keys and values and a size cap.
function Schema.map(keyValidator: Validator, valueValidator: Validator, maxEntries: number): Validator
	return function(value: unknown): boolean
		if type(value) ~= "table" or getmetatable(value) ~= nil then
			return false
		end
		local count = 0
		for key, element in value :: { [any]: any } do
			count += 1
			if count > maxEntries or not keyValidator(key) or not valueValidator(element) then
				return false
			end
		end
		return true
	end
end

function Schema.optional(inner: Validator): Validator
	return function(value: unknown): boolean
		return value == nil or inner(value)
	end
end

-- A plain array with no holes, no extra keys, and a length cap.
function Schema.array(inner: Validator, maxLength: number): Validator
	return function(value: unknown): boolean
		if type(value) ~= "table" or getmetatable(value) ~= nil then
			return false
		end
		local list = value :: { [any]: any }
		local count = 0
		for key in list do
			count += 1
			if type(key) ~= "number" or count > maxLength then
				return false
			end
		end
		if count ~= #list then
			return false
		end
		for _, element in list do
			if not inner(element) then
				return false
			end
		end
		return true
	end
end

-- A table with exactly these fields (missing optional fields allowed, unknown fields rejected).
function Schema.struct(fields: { [string]: Validator }): Validator
	return function(value: unknown): boolean
		if type(value) ~= "table" or getmetatable(value) ~= nil then
			return false
		end
		local record = value :: { [any]: any }
		for key in record do
			if type(key) ~= "string" or fields[key] == nil then
				return false
			end
		end
		for name, validate in fields do
			if not validate(record[name]) then
				return false
			end
		end
		return true
	end
end

-- One validator per argument, and no extra arguments. A missing argument counts as nil, so it
-- passes only where the validator is optional.
function Schema.args(...: Validator): (...unknown) -> boolean
	local validators = { ... }
	local expected = #validators
	return function(...: unknown): boolean
		if select("#", ...) > expected then
			return false
		end
		for index = 1, expected do
			if not validators[index]((select(index, ...))) then
				return false
			end
		end
		return true
	end
end

return table.freeze(Schema)
