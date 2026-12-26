--!strict
-- Finds instance leaks: count what exists, play for a while, count again, list what grew.
-- Works on both sides; run it where memory grows. A full count of a big game costs a frame or
-- two, so take one per minute or per round, never per frame.

export type Census = { total: number, counts: { [string]: number } }
export type Growth = { group: string, before: number, after: number }

-- Groups by class and by the place it sits in ("Part in Workspace.Effects"), which names the leak.
local function take(root: Instance): Census
	local counts: { [string]: number } = {}
	local places: { [Instance]: string } = {} -- many siblings share one parent
	local total = 0
	for _, instance in root:GetDescendants() do
		local parent = instance.Parent
		if parent then
			local place = places[parent]
			if not place then
				place = parent:GetFullName()
				places[parent] = place
			end
			local group = `{instance.ClassName} in {place}`
			counts[group] = (counts[group] or 0) + 1
			total += 1
		end
	end
	return { total = total, counts = counts }
end

-- Largest growth first. Compare moments that should look alike: the same lobby, the same player
-- count, after the round was cleaned up.
local function compare(before: Census, after: Census, smallestGrowth: number): { Growth }
	local grown: { Growth } = {}
	for group, count in after.counts do
		local earlier = before.counts[group] or 0
		if count - earlier >= smallestGrowth then
			grown[#grown + 1] = { group = group, before = earlier, after = count }
		end
	end
	table.sort(grown, function(a: Growth, b: Growth): boolean
		local first, second = a.after - a.before, b.after - b.before
		return if first ~= second then first > second else a.group < b.group
	end)
	return grown
end

return table.freeze({ take = take, compare = compare })
