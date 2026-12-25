# Serialization, quantization, deltas

Use for data sent many times per second (positions, aim, entity state). Do not hand-pack rare, small messages; plain tables are clearer.

## Size intuition (community-measured, verify for your case)

| Value | Approx bytes in a remote payload |
|---|---|
| number | 9 |
| boolean | 2 |
| Vector3 | 13 |
| CFrame | 14-20 |
| string | length + 2-3 |
| Instance reference | ~6 |

Buffers send their bytes plus about 4 bytes of overhead, and compressible buffers shrink, so measure the real size in Studio: oversized unreliable payloads log how many bytes they went over. Budget unreliable payloads by their uncompressed size (about 990 bytes for one buffer).

## Packer

`assets/Packer.luau` is a growable writer and a bounds-checked reader. Use it for anything with mixed fields; use the raw loop below only for large uniform arrays.

```lua
--!strict
local Packer = require(script.Parent.Packer)

export type Aim = { yaw: number, pitch: number, firing: boolean, crouched: boolean }

local function encode(aim: Aim): buffer -- 4 bytes instead of about 40 as a table
	local w = Packer.writer(4)
	w.angle(aim.yaw)
	w.quantized(aim.pitch, -math.pi / 2, math.pi / 2)
	w.flags({ aim.firing, aim.crouched })
	return w.finish()
end

-- Server side of a client payload: decode everything, then check once.
local function decode(data: buffer): Aim?
	local r = Packer.reader(data)
	local yaw, pitch = r.angle(), r.quantized(-math.pi / 2, math.pi / 2)
	local flags = r.flags(2)
	if r.failed or not r.atEnd() then
		return nil
	end
	return { yaw = yaw, pitch = pitch, firing = flags[1], crouched = flags[2] }
end

return table.freeze({ encode = encode, decode = decode })
```

Declare the remote with `Schema.args(Schema.buffer(4, 4))`.

## Packing entity positions

```lua
--!strict
-- 2 bytes id + 3 x 2 bytes quantized position = 8 bytes per entity, versus ~22 as id + Vector3.
local function pack(ids: { number }, positions: { Vector3 }, origin: Vector3, scale: number): buffer
	local count = #ids
	local packed = buffer.create(count * 8)
	for index = 1, count do
		local offset = (index - 1) * 8
		local relative = (positions[index] - origin) / scale
		buffer.writeu16(packed, offset, ids[index])
		buffer.writei16(packed, offset + 2, math.clamp(math.round(relative.X), -32768, 32767))
		buffer.writei16(packed, offset + 4, math.clamp(math.round(relative.Y), -32768, 32767))
		buffer.writei16(packed, offset + 6, math.clamp(math.round(relative.Z), -32768, 32767))
	end
	return packed
end

local function unpackInto(packed: buffer, origin: Vector3, scale: number, out: { [number]: Vector3 })
	for offset = 0, buffer.len(packed) - 8, 8 do
		local id = buffer.readu16(packed, offset)
		out[id] = origin + Vector3.new(
			buffer.readi16(packed, offset + 2),
			buffer.readi16(packed, offset + 4),
			buffer.readi16(packed, offset + 6)
		) * scale
	end
end

return table.freeze({ pack = pack, unpackInto = unpackInto })
```

`scale` sets precision: 0.05 studs per step covers about +/-1600 studs around `origin`. Choose origin per region or per player.

## Server-side checks on buffers from clients

A client-sent buffer is untrusted: check `typeof(value) == "buffer"`, an exact expected length or a maximum, and every decoded value's range before use. Reading past the end errors, so validate length first.

## Deltas

- Keep the last-sent value per player per key on the server; send only changed keys (the `Replicator` does this per tick).
- For numbers, skip sends below a threshold (position moved less than 0.1 stud).
- Send a full snapshot on join and after a reliable resync request; deltas afterwards.
- Unreliable deltas can be lost: send absolute values on unreliable channels (latest position), never increments.
