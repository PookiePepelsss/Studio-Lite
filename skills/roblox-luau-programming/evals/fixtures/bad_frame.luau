--!strict
local RunService = game:GetService("RunService")
RunService.Heartbeat:Connect(function(dt)
	local info = { t = dt }
	label.Text = "x" .. dt
end)
