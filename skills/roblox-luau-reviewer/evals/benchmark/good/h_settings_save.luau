--!strict
local HttpService = game:GetService("HttpService")
local function report(errorText: string)
	pcall(function()
		HttpService:PostAsync(Config.errorUrl, HttpService:JSONEncode({ text = errorText }))
	end)
end
return report
