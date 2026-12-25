--!strict
-- Owns everything a feature creates and tears it down in one call, newest first: connections,
-- instances, threads, functions, or other Cleaners. The usual cure for leaks per player,
-- character, round, or tool.

export type Task = RBXScriptConnection | Instance | thread | (() -> ()) | Cleaner

export type Cleaner = {
	add: <T>(item: T) -> T, -- returns what you gave it, so it can wrap a constructor
	attach: (instance: Instance) -> (), -- cleans itself when this instance is destroyed
	clean: () -> (), -- safe to call twice; reusable afterwards
}

local function dispose(item: any)
	local kind = typeof(item)
	if kind == "RBXScriptConnection" then
		item:Disconnect()
	elseif kind == "Instance" then
		item:Destroy()
	elseif kind == "thread" then
		if item ~= coroutine.running() and coroutine.status(item) ~= "dead" then
			task.cancel(item)
		end
	elseif kind == "function" then
		(item :: () -> ())()
	elseif kind == "table" and type(item.clean) == "function" then
		(item.clean :: () -> ())()
	else
		error(`Cleaner cannot clean a {kind}`)
	end
end

local function new(): Cleaner
	local items: { any } = {}

	local function clean()
		-- Detach the list first: a cleanup function may add to or clean this Cleaner again.
		local batch = items
		items = {}
		for index = #batch, 1, -1 do
			local ok, err = pcall(dispose, batch[index])
			if not ok then
				warn(`[Cleaner] {err}`) -- one bad item must not strand the rest
			end
		end
	end

	local function add<T>(item: T): T
		items[#items + 1] = item
		return item
	end

	return {
		add = add,
		attach = function(instance: Instance)
			add(instance.Destroying:Connect(clean))
		end,
		clean = clean,
	}
end

return table.freeze({ new = new })
