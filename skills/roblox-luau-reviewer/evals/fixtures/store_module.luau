--!strict
local DataStoreService = game:GetService("DataStoreService")
local store = DataStoreService:GetDataStore("Profiles")
local M = {}

function M.load(userId: number): any
	local ok, data = pcall(store.GetAsync, store, `p_{userId}`)
	local profile = if ok then data else nil
	return profile
end

function M.save(id: number, profile: any)
	pcall(store.SetAsync, store, "p_" .. id, profile)
end

return M
