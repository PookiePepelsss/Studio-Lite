local options = HttpService:JSONDecode(__slCheckOptions)
local DEPRECATED = {
	{ "[^%w_%.:]wait%(", "wait() -> task.wait()" },
	{ "[^%w_%.:]spawn%(", "spawn() -> task.spawn()" },
	{ "[^%w_%.:]delay%(", "delay() -> task.delay()" },
	{ "[^%w_%.:]tick%(", "tick() -> os.clock()/os.time()" },
	{ "[Hh]umanoid[%w_]*:LoadAnimation", "Humanoid:LoadAnimation -> Animator:LoadAnimation" },
	{ ":GetMouse%(", "GetMouse -> UserInputService" },
	{ "%f[%w]BodyVelocity%f[^%w]", "body mover -> constraints" },
	{ "%f[%w]BodyPosition%f[^%w]", "body mover -> constraints" },
	{ "%f[%w]BodyGyro%f[^%w]", "body mover -> constraints" },
	{ "%f[%w]BodyForce%f[^%w]", "body mover -> constraints" },
	{ "%f[%w]BodyThrust%f[^%w]", "body mover -> constraints" },
	{ "%f[%w]BodyAngularVelocity%f[^%w]", "body mover -> constraints" },
	{ "%f[%w]RocketPropulsion%f[^%w]", "body mover -> constraints" },
	{ "FindPartOnRay", "FindPartOnRay -> workspace:Raycast" },
	{ "FindPartsInRegion3", "FindPartsInRegion3 -> GetPartBoundsInBox" },
	{ "[gs]etfenv", "getfenv/setfenv deoptimises the script" },
	{ ":InvokeClient%(", "InvokeClient can hang the server" },
	{ "[^%w_]loadstring%(", "loadstring" },
	{ ":Remove%(%)", "Remove() -> Destroy()" },
}

local targets, missing = {}, {}
if options.paths and #options.paths > 0 then
	for _, p in options.paths do
		local inst = path(p)
		if inst and inst:IsA("LuaSourceContainer") then targets[#targets + 1] = inst
		elseif inst then for _, d in inst:GetDescendants() do if d:IsA("LuaSourceContainer") then targets[#targets + 1] = d end end
		else missing[#missing + 1] = p end
	end
else
	targets = scripts(options.root)
end

local allowed = nil
if options.gui_allowlist then
	local list = path(options.gui_allowlist)
	if list and list:IsA("LuaSourceContainer") then allowed = list.Source end
end

local problems, checked = {}, 0
local function add(inst, line, text)
	problems[#problems + 1] = inst:GetFullName() .. (line and (":" .. line) or "") .. "  " .. text
end

for _, p in missing do problems[#problems + 1] = p .. "  NOT FOUND, not checked" end

for _, inst in targets do
	local ok, source = pcall(function() return inst.Source end)
	if ok then
		checked += 1
		if options.require_strict and source:sub(1, 9) ~= "--!strict" then add(inst, nil, "not --!strict") end
		local compiled, err = loadstring(source)
		if not compiled then add(inst, nil, "does not compile: " .. tostring(err):gsub("^[^:]*:", "")) end
		local n, comments = 0, 0
		for line in (source .. "\n"):gmatch("(.-)\n") do
			n += 1
			local trimmed = line:match("^%s*(.-)$")
			if trimmed:sub(1, 2) == "--" and trimmed:sub(1, 3) ~= "--!" then
				comments += 1
			elseif trimmed ~= "" then
				for _, rule in DEPRECATED do
					if (" " .. line):find(rule[1]) then add(inst, n, rule[2]) end
				end
				if allowed then
					local guiName = line:match("%.Name%s*=%s*\"([^\"]+)\"")
					if guiName and source:find("ScreenGui", 1, true) and source:find("Instance%.new%(%s*\"ScreenGui\"") then
						if guiName == "ScreenGui" then add(inst, n, "a GUI named plain \"ScreenGui\"")
						elseif not allowed:find("\"" .. guiName .. "\"", 1, true) and not allowed:find("[%s{,]" .. guiName .. "%s*=") then
							add(inst, n, "GUI name \"" .. guiName .. "\" may be missing from the GUI allow list")
						end
					end
				end
			end
		end
		if options.no_comments and comments > 0 then add(inst, nil, comments .. " comment line(s)") end
	end
end

if allowed then
	local starter = game:GetService("StarterGui")
	for _, gui in starter:GetChildren() do
		if gui:IsA("ScreenGui") then
			if gui.Name == "ScreenGui" then add(gui, nil, "StarterGui GUI named plain \"ScreenGui\"")
			elseif not allowed:find("\"" .. gui.Name .. "\"", 1, true) and not allowed:find("[%s{,]" .. gui.Name .. "%s*=") then
				add(gui, nil, "StarterGui GUI \"" .. gui.Name .. "\" is not in the GUI allow list")
			end
		end
	end
end

return checked .. " script(s) checked, " .. #problems .. " problem(s)" .. (#problems > 0 and (":\n" .. table.concat(problems, "\n")) or "")
