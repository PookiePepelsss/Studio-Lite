--!strict
local HttpService = game:GetService("HttpService")
local function post(body: string)
	HttpService:RequestAsync({ Url = "https://example.com", Method = "POST", Body = body })
end
