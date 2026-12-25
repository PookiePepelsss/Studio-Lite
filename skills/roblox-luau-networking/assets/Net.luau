--!strict
-- One registry for every remote: declared once, validated, rate limited, quiet on rejection.
-- Server: Net.serve(definitions) once, then Net.on(name, handler) per remote.
-- Client: Net.remote(name) returns the instance to fire or listen on.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

export type Definition = {
	name: string,
	unreliable: boolean?, -- loss-tolerant, frequently resent data only
	validate: (...unknown) -> boolean, -- usually Schema.args(...)
	burst: number, -- calls allowed at once
	perSecond: number, -- sustained calls per second
}

type Bucket = { tokens: number, last: number }
type Entry = {
	definition: Definition,
	remote: RemoteEvent | UnreliableRemoteEvent,
	buckets: { [Player]: Bucket },
}

export type ViolationHandler = (player: Player, remoteName: string, reason: string) -> ()

local entries: { [string]: Entry } = {}
local onViolation: ViolationHandler? = nil

local function folder(): Instance
	if RunService:IsServer() then
		local existing = ReplicatedStorage:FindFirstChild("Remotes")
		if existing then
			return existing
		end
		local created = Instance.new("Folder")
		created.Name = "Remotes"
		created.Parent = ReplicatedStorage
		return created
	end
	local found = ReplicatedStorage:WaitForChild("Remotes", 30)
	assert(found, "Net: Remotes folder did not replicate")
	return found
end

local function report(player: Player, remoteName: string, reason: string)
	local handler = onViolation
	if handler then
		handler(player, remoteName, reason)
	end
end

local function allow(entry: Entry, player: Player): boolean
	local now = os.clock()
	local bucket = entry.buckets[player]
	if not bucket then
		bucket = { tokens = entry.definition.burst, last = now }
		entry.buckets[player] = bucket
	end
	local definition = entry.definition
	bucket.tokens = math.min(definition.burst, bucket.tokens + (now - bucket.last) * definition.perSecond)
	bucket.last = now
	if bucket.tokens < 1 then
		return false
	end
	bucket.tokens -= 1
	return true
end

local Net = {}

-- Server only. Creates every remote; call once at startup before any Net.on.
function Net.serve(definitions: { Definition }, violationHandler: ViolationHandler?)
	assert(RunService:IsServer(), "Net.serve is server-only")
	onViolation = violationHandler
	local parent = folder()
	for _, definition in definitions do
		assert(entries[definition.name] == nil, `Net: duplicate remote {definition.name}`)
		local remote: RemoteEvent | UnreliableRemoteEvent = if definition.unreliable
			then Instance.new("UnreliableRemoteEvent")
			else Instance.new("RemoteEvent")
		remote.Name = definition.name
		remote.Parent = parent
		entries[definition.name] = { definition = definition, remote = remote, buckets = {} }
	end
	Players.PlayerRemoving:Connect(function(player: Player)
		for _, entry in entries do
			entry.buckets[player] = nil
		end
	end)
end

-- Server only. The handler runs only for a connected player, within the rate limit, with a valid payload.
-- Handler errors are logged server-side and never reach the client.
function Net.on(name: string, handler: (player: Player, ...any) -> ())
	local entry = entries[name]
	assert(entry, `Net: unknown remote {name}`)
	local definition = entry.definition
	local event = (entry.remote :: any).OnServerEvent :: RBXScriptSignal
	event:Connect(function(player: Player, ...: unknown)
		if player.Parent ~= Players then
			return
		end
		-- Rate limit first: it is the cheapest check, and junk calls must cost tokens too, or a
		-- client can spend server time on validating endless bad payloads.
		if not allow(entry, player) then
			report(player, name, "rate limit")
			return
		end
		if not definition.validate(...) then
			report(player, name, "invalid payload")
			return
		end
		local ok, err = pcall(handler, player, ...)
		if not ok then
			warn(`[Net] {name} handler error: {err}`)
		end
	end)
end

function Net.fireClient(name: string, player: Player, ...: any)
	local entry = entries[name]
	assert(entry, `Net: unknown remote {name}`);
	(entry.remote :: any):FireClient(player, ...)
end

function Net.fireAll(name: string, ...: any)
	local entry = entries[name]
	assert(entry, `Net: unknown remote {name}`);
	(entry.remote :: any):FireAllClients(...)
end

-- Client: the remote to FireServer or listen on (OnClientEvent).
function Net.remote(name: string): RemoteEvent | UnreliableRemoteEvent
	local remote = folder():WaitForChild(name, 30)
	assert(remote and (remote:IsA("RemoteEvent") or remote:IsA("UnreliableRemoteEvent")), `Net: remote {name} missing`)
	return remote :: any
end

return table.freeze(Net)
