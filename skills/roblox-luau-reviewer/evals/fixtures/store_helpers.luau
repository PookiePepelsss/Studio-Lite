--!strict
local DataStoreService = game:GetService("DataStoreService")
local store = DataStoreService:GetDataStore("Coins")

local function read(key: string): any
	local ok, value = pcall(store.GetAsync, store, key)
	return if ok then value else nil
end

local function write(key: string, value: any)
	pcall(store.SetAsync, store, key, value)
end

local function addCoins(userId: number, amount: number)
	local coins = read("coins_" .. userId) or 0
	write("coins_" .. userId, coins + amount)
end

return addCoins
