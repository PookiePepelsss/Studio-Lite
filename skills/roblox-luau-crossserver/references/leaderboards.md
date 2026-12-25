# Global leaderboards

`assets/Leaderboard.luau` on an OrderedDataStore: scores are collected in memory, written in batches, and read once per server per refresh.

```lua
--!strict
-- ServerScriptService/Server/WinsBoard.server.luau
local Players = game:GetService("Players")

local Leaderboard = require(script.Parent.Leaderboard)

-- The week number in the name starts a fresh board every week (Thursday 00:00 UTC); the old ones stay readable.
local week = os.time() // (7 * 24 * 3600)
local wins = Leaderboard.new({ name = `Wins_W{week}`, size = 50, refreshSeconds = 60, keep = "highest" }, function(rows)
	for _, row in rows do
		print(row.rank, row.userId, row.score) -- update the board's labels here
	end
end)

Players.PlayerRemoving:Connect(function(player: Player)
	wins.flush(player.UserId)
end)
game:BindToClose(wins.stop)

return wins
```

- The board is a copy for display. The real score stays in the player's saved data; never read a balance back from the board, and never pay rewards from a cached list. For season rewards, read the final board once, under a `MemoryLock`, and record each payout by id.
- `highest` for records (best time, most kills in a round); `latest` for amounts that can fall (coins).
- Values are whole numbers. Submit times as milliseconds, and negate them (or sort ascending) when lower is better.
- A server that stays up over the week boundary keeps its old name: create a new board when the week changes.
- Show names with `Players:GetNameFromUserIdAsync` in a `pcall`, cached by user id, and leave a placeholder until it answers.
- Boards that must update within seconds belong in a MemoryStore sorted map, with the OrderedDataStore as the lasting copy.
