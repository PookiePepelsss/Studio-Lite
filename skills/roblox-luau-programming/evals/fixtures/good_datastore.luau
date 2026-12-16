--!strict
local DataStoreService = game:GetService("DataStoreService")
local store = DataStoreService:GetDataStore("PlayerData_v1")
local loaded: { [number]: boolean } = {}
local function save(userId: number)
	if not loaded[userId] then
		return
	end
	local ok = pcall(function()
		return store:UpdateAsync("Player_" .. userId, function(old)
			return old
		end)
	end)
	if not ok then
		warn("save failed")
	end
end
game:BindToClose(function()
	save(0)
end)
