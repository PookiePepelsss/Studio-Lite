--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local status = ReplicatedStorage.RoundStatus
while true do
	for secondsLeft = 30, 0, -1 do
		status.Value = `Next round in {secondsLeft}`
		task.wait(1)
	end
	Round.play()
end
