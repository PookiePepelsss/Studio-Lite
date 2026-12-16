local DSS = game:GetService("DataStoreService")
local store = DSS:GetDataStore("x")
local function save(p)
	local d = store:GetAsync("Player_" .. p.UserId)
	store:SetAsync("Player_" .. p.UserId, d)
end
