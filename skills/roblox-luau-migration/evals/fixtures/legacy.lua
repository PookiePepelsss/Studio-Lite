local DSS = game:GetService("DataStoreService")
local store = DSS:GetDataStore("Data")
spawn(function()
	while true do
		wait(1)
		local bv = Instance.new("BodyVelocity", workspace.Part)
		local hit = workspace:FindPartOnRay(Ray.new(Vector3.new(), Vector3.new(0, -10, 0)))
	end
end)
local d = store:GetAsync("k")
store:SetAsync("k", d)
-- wait(5) in a comment must not count
