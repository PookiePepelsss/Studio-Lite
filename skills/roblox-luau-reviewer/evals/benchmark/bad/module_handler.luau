-- EXPECT SEC-12: connected in module_main.luau; nothing checks the amount
local Bank = {}
function Bank.onDeposit(player, amount)
	local account = Bank.accounts[player]
	account.cash = account.cash - amount
	account.saved = account.saved + amount
end
return Bank
