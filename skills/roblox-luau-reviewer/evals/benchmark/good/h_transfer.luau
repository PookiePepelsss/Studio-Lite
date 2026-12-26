--!strict
local function isWholePositive(value: unknown): boolean
	return type(value) == "number" and value > 0 and value % 1 == 0 and value < 1e9
end
local lastSend: { [Player]: number } = {}
local function send(sender: Player, targetId: unknown, coins: unknown)
	if not isWholePositive(coins) or type(targetId) ~= "number" or os.clock() - (lastSend[sender] or 0) < 1 then
		return
	end
	lastSend[sender] = os.clock()
	local from, to = Data.get(sender), Data.byUserId(targetId)
	if from and to and from ~= to and from.coins >= coins then
		from.coins -= coins
		to.coins += coins
	end
end
game.ReplicatedStorage.Send.OnServerEvent:Connect(send)
