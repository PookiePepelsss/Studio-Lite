-- EXPECT SEC-09
local Bank = require(script.Parent.module_handler)
game.ReplicatedStorage.Deposit.OnServerEvent:Connect(Bank.onDeposit)
