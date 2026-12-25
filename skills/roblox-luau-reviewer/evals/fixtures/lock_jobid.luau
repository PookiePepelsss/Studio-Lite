--!strict
-- Planted: the lock identifies the server, not the session.
local DataStoreService = game:GetService("DataStoreService")
local store = DataStoreService:GetDataStore("Data")

local function load(key: string)
	local jobId = game.JobId
	return store:UpdateAsync(key, function(old)
		if old and old.lock and old.lock.jobId ~= jobId then
			return nil
		end
		old.lock = { jobId = jobId }
		return old
	end)
end

game:BindToClose(function() end)

return { load = load }
