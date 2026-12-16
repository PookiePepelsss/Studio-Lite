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

-- Exact arity plus one validator per argument.
function Schema.args(...: Validator): (...unknown) -> boolean
	local validators = { ... }
	local expected = #validators
	return function(...: unknown): boolean
		if select("#", ...) ~= expected then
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
