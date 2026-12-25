--!strict
local DataStoreService = game:GetService("DataStoreService")
local codes = DataStoreService:GetDataStore("Codes")

local function redeem(userId: number, code: string): boolean
	local ok, used = pcall(function()
		return codes:GetAsync(code .. "_" .. userId)
	end)
	if not ok or used then
		return false
	end
	return (pcall(codes.SetAsync, codes, code .. "_" .. userId, true))
end

return redeem
