--!strict
local Net = require(game.ReplicatedStorage.Shared.Net)
local Schema = require(game.ReplicatedStorage.Shared.Schema)
Net.serve({
	{ name = "Deposit", validate = Schema.args(Schema.integer(1, 1000000)), burst = 2, perSecond = 1 },
})
Net.on("Deposit", function(player: Player, amount: number)
	local wallet = Wallets.get(player)
	if wallet and wallet.cash >= amount then
		wallet.cash -= amount
		wallet.saved += amount
	end
end)
