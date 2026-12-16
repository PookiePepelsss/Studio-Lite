--!strict
-- MessagingService wrapper: size check, message ids, duplicate drop, safe handlers.
-- Delivery is best effort: use messages as hints that never create or remove value.

local HttpService = game:GetService("HttpService")
local MessagingService = game:GetService("MessagingService")

export type Envelope = { id: string, sentAt: number, body: any }

local seenIds: { [string]: boolean } = {}
local seenOrder: { string } = {}

local function remember(id: string): boolean
	if seenIds[id] then
		return false
	end
	seenIds[id] = true
	seenOrder[#seenOrder + 1] = id
	if #seenOrder > 1100 then
		-- forget the oldest 100 in one shift; ids older than this window are long expired
		for index = 1, 100 do
			seenIds[seenOrder[index]] = nil
		end
		table.move(seenOrder, 101, #seenOrder, 1)
		for index = #seenOrder - 99, #seenOrder do
			seenOrder[index] = nil
		end
	end
	return true
end

local Messenger = {}

-- Publishes `body` with an id. Returns false if too large or the call failed (caller decides).
function Messenger.publish(topic: string, body: any): boolean
	local envelope: Envelope = { id = HttpService:GenerateGUID(false), sentAt = os.time(), body = body }
	local encoded = HttpService:JSONEncode(envelope)
	if #encoded > 1000 then -- the documented message limit is 1 kB; leave headroom
		warn(`[Messenger] message for {topic} is {#encoded} bytes; send an id and store the data elsewhere`)
		return false
	end
	local ok, err = pcall(MessagingService.PublishAsync, MessagingService, topic, encoded)
	if not ok then
		warn(`[Messenger] publish to {topic} failed: {err}`)
	end
	return ok
end

-- Subscribes with duplicate dropping and an error boundary. Returns the connection, or nil on failure.
function Messenger.subscribe(topic: string, handler: (body: any, envelope: Envelope) -> ()): RBXScriptConnection?
	local ok, connection = pcall(MessagingService.SubscribeAsync, MessagingService, topic, function(message: any)
		local decoded, envelope = pcall(HttpService.JSONDecode, HttpService, message.Data)
		if not decoded or type(envelope) ~= "table" or type(envelope.id) ~= "string" then
			return
		end
		if not remember(envelope.id) then
			return -- already handled
		end
		local handled, err = pcall(handler, envelope.body, envelope)
		if not handled then
			warn(`[Messenger] handler for {topic} failed: {err}`)
		end
	end)
	if not ok then
		warn(`[Messenger] subscribe to {topic} failed: {connection}`)
		return nil
	end
	return connection
end

return table.freeze(Messenger)
