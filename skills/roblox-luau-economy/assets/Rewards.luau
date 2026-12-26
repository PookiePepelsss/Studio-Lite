--!strict
-- Daily rewards with a streak, and promo codes, on the ledger. Server-only and pure: pass the
-- server's os.time(), never a time or a reward from the client.

local Ledger = require(script.Parent.Ledger)

export type DailyState = { lastDay: number, streak: number } -- keep it in the player's record

export type Code = {
	change: Ledger.Change,
	expiresAt: number?, -- os.time() value
}

local function dayOf(now: number): number
	return now // 86400 -- UTC days
end

local function newDaily(): DailyState
	return { lastDay = 0, streak = 0 }
end

local function secondsUntilNextDay(now: number): number
	return 86400 - now % 86400
end

-- `ladder[1]` is day one. After the last step it starts over; a missed day goes back to step one.
-- Returns the new streak, or nil and a reason.
local function claimDaily(
	wallet: Ledger.Wallet,
	state: DailyState,
	ladder: { Ledger.Change },
	now: number,
	limits: Ledger.Limits
): (number?, string?)
	local today = dayOf(now)
	if today <= state.lastDay then
		return nil, "already claimed" -- also when a server's clock runs behind the last one
	end
	local streak = if today == state.lastDay + 1 then state.streak + 1 else 1
	local ok, reason = Ledger.apply(wallet, `daily:{today}`, ladder[(streak - 1) % #ladder + 1], limits)
	if not ok then
		return nil, reason
	end
	state.lastDay = today
	state.streak = streak
	return streak, nil
end

-- `typed` is what the player entered. Rate limit the remote: codes can be guessed.
local function redeemCode(
	wallet: Ledger.Wallet,
	codes: { [string]: Code }, -- server-only table, names in capitals
	typed: string,
	now: number,
	limits: Ledger.Limits
): (boolean, string?)
	local name = string.upper(string.match(typed, "^%s*(.-)%s*$") or "")
	local code = codes[name]
	if not code then
		return false, "unknown code"
	end
	local id = `code:{name}`
	if Ledger.isApplied(wallet, id) then
		return false, "already redeemed"
	end
	local expiresAt = code.expiresAt
	if expiresAt and now >= expiresAt then
		return false, "expired"
	end
	local change = table.clone(code.change)
	change.once = true
	return Ledger.apply(wallet, id, change, limits)
end

return table.freeze({
	newDaily = newDaily,
	claimDaily = claimDaily,
	redeemCode = redeemCode,
	secondsUntilNextDay = secondsUntilNextDay,
})
