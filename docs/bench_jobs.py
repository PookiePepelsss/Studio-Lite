"""The baseplate jobs, each done two ways. Both ways must reach the same result; that is checked after every run.

ways: mcp = Roblox's Studio MCP alone, lite = Studio Lite, used the way its skill says: what is known goes in one call."""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]

import jobs  # noqa: E402
from bench_place import IMAGE, IMAGE_NEW, MODELS, TOPICS  # noqa: E402

ROOT = "ServerScriptService."
# Every one of these lines has to be in the answer, or the job counts as failed.
MUST_FIND = {
    "streak reward claim": ["function M.claim", "function M.load", "function M.showStreak", "STREAK_RESET = 172800"],
    "hatch egg luck": ["function M.hatch(", "function M.hatchLuck", "function M.playHatch", "HATCH_LUCK = 0.5"],
    "stamina sprint dodge": ["function M.drain", "function M.dodge", "function M.showStamina", "STAMINA_DRAIN = 12"],
    **{word: [f"function M.{verb}{word.capitalize()}" for verb in ("gain", "spend", "show")] + [f"{word.upper()}_MAX = "] for word in TOPICS},
}
WANTED = [("Rewards.DailyReward", "claim"), ("Pets.EggService", "hatch"), ("Data.PlayerData", "load"), *((homes[0], "gain" + word.capitalize()) for word, homes in TOPICS.items())]
LISTED = ["Economy.ShopService", "Pets.PetFollow", "Farm.FarmService", "Mine.MineRules", "Tower.TowerSync", "Bakery.BakeryStorage", "Harbor.HarborMenu", "Forge.ForgeEffects"]
WHOLE = "Economy.TradeService"
EDITS = [(homes[0], f"record.{word} += value", f"record.{word} += value * 2") for word, homes in list(TOPICS.items())[:6]]
NAMES, _number = {}, 0
for _model, _parts in MODELS.items():
    NAMES[_model] = {}
    for _part in _parts:
        _number += 1
        NAMES[_model][f"Part{_number:02d}"] = f"{_part[4]} {_part[3]}"
PAIRS = [["Workspace.Olds.bed", "Workspace.Olds.crate"], ["Workspace.Olds.oven", "Workspace.Olds.well"]]
SPOTS = [((x, 22, z + 26), (x, 2, z)) for z in (20, 36, 52) for x in (-20, 20)]
LIST_FUNCTIONS = """local out = {}
for _, name in game:GetService("HttpService"):JSONDecode([=[%s]=]) do
	local at = game.ServerScriptService for _, k in name:split(".") do at = at[k] end
	local lines = at.Source:split("\\n") out[#out + 1] = name .. " " .. #lines .. " lines"
	for n, line in lines do local f = line:match("^function ([%%w_.:]+)") if f then out[#out + 1] = n .. " " .. f end end
end
return table.concat(out, "\\n")"""
FIND_IMAGE = """local out = {}
for _, root in { workspace, game.ServerScriptService, game.ReplicatedStorage } do for _, d in root:GetDescendants() do
	if d:IsA("Decal") and d.Texture:find("%s", 1, true) then out[#out + 1] = d:GetFullName()
	elseif d:IsA("LuaSourceContainer") and d.Source:find("%s", 1, true) then out[#out + 1] = d:GetFullName() end
end end
return table.concat(out, "\\n")"""
SWAP_IMAGE = """local n = 0
for _, root in { workspace, game.ServerScriptService, game.ReplicatedStorage } do for _, d in root:GetDescendants() do
	if d:IsA("Decal") and d.Texture:find("%s", 1, true) then d.Texture = d.Texture:gsub("%s", "%s") n += 1
	elseif d:IsA("LuaSourceContainer") and d.Source:find("%s", 1, true) then d.Source = d.Source:gsub("%s", "%s") n += 1 end
end end
return n"""
BOX = """local function box(list)
	local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
	for _, p in list do low = low:Min(p.Position - p.Size / 2) high = high:Max(p.Position + p.Size / 2) end
	return low, high
end
"""
SORT = BOX + """local parts, group = workspace.Pile:GetChildren(), {}
for i in parts do group[i] = i end
local function top(i) while group[i] ~= i do i = group[i] end return i end
for a = 1, #parts do for b = a + 1, #parts do
	local gap = (parts[a].Position - parts[b].Position):Abs() - (parts[a].Size + parts[b].Size) / 2
	if math.max(gap.X, gap.Y, gap.Z) < 0.05 then group[top(a)] = top(b) end
end end
local by, order, out = {}, {}, {}
for i, p in parts do local k = top(i) if not by[k] then by[k] = {} order[#order + 1] = k end table.insert(by[k], p) end
local paint = { "ff0000", "00c000", "0040ff", "ffff00", "ff00ff" }
local look = Instance.new("Folder") look.Name = "Look"
for n, k in order do
	local low, high = box(by[k])
	out[#out + 1] = string.format("G%d size %.2f %.2f %.2f middle %.1f %.1f %.1f", n, high.X - low.X, high.Y - low.Y, high.Z - low.Z, ((low + high) / 2).X, ((low + high) / 2).Y, ((low + high) / 2).Z)
	local m = Instance.new("Model") m.Name = "G" .. n m.Parent = look
	for i, p in by[k] do
		out[#out + 1] = string.format("  %s %s size %.2f %.2f %.2f low %.2f", paint[i], p.Name, p.Size.X, p.Size.Y, p.Size.Z, p.Position.Y - p.Size.Y / 2 - low.Y)
		local c = p:Clone() c.Color = Color3.fromHex(paint[i]) c.Parent = m
	end
end
look.Parent = workspace
return table.concat(out, "\\n")"""
FINISH = BOX + """local plan = game:GetService("HttpService"):JSONDecode([[%s]])
workspace.Look:Destroy()
local pile, out, edge = workspace.Pile, {}, nil
for name, names in plan do
	local model, list = Instance.new("Model"), {}
	for old, new in names do
		local p, words = pile[old], new:split(" ")
		p.Name = words[1] p.Color = Color3.fromHex(words[2]) p.Material = Enum.Material.SmoothPlastic p.Parent = model list[#list + 1] = p
	end
	model.Name = name model.Parent = pile
	local old = {}
	for _, p in workspace.Olds[name]:GetChildren() do if p.Transparency < 1 then old[#old + 1] = p end end
	local low, high = box(old) local want = high - low low, high = box(list) local have = high - low
	local times = math.min(want.X / have.X, want.Z / have.Z) local middle = Vector3.new((low.X + high.X) / 2, low.Y, (low.Z + high.Z) / 2)
	for _, p in list do p.Size *= times p.Position = middle + (p.Position - middle) * times end
	low, high = box(list) edge = edge or low.Z
	for _, p in list do p.Position += Vector3.new(0, 0, edge - low.Z) end
	edge += high.Z - low.Z + 1.5
	out[#out + 1] = string.format("%%s %%.2f %%.2f %%.2f old %%.2f %%.2f %%.2f", name, high.X - low.X, high.Y - low.Y, high.Z - low.Z, want.X, want.Y, want.Z)
end
return table.concat(out, "\\n")"""
SERVER = 'local claim = require(game.ServerScriptService.Rewards.DailyReward).claim return "claims without a record: " .. claim(game.Players:GetPlayers()[1]) .. ", ready " .. tostring(workspace:GetAttribute("Ready"))'
CLIENT = 'return "client sees ready: " .. tostring(workspace:GetAttribute("Ready"))'




def ranged(path, first, last):
    return {"target_file": "game." + path, "datamodel_type": "Edit", "should_read_entire_file": False, "start_line_one_indexed": first, "end_line_one_indexed_inclusive": last}


def photo(camera, target, side="Edit"):
    return {"capture_id": "bench", "datamodel_type": side, "camera_position": [round(v, 2) for v in camera], "look_at_position": [round(v, 2) for v in target]}


def skill(way, call, state):
    """Studio Lite tells every session to load its skill first; that costs tokens too."""
    if way == "lite":
        call("skill", {"name": "studio-lite"})


def topics(way, call, state):
    if way == "lite":
        answer = call("read", {"items": ["?" + words for words in MUST_FIND], "max_chars": 60000})
        missed = [line for lines in MUST_FIND.values() for line in lines if line not in answer]
        if missed:
            raise RuntimeError(f"topics missed: {missed}")
        path, state["ranges"] = "", []
        for name, first, last in re.findall(r"^== (.*):(\d+)-(\d+)$", answer, re.M):
            path = name or path
            state["ranges"].append((path, int(first), int(last)))
        return
    for words in MUST_FIND:
        call("script_grep", {"query": words.split()[0], "datamodel_type": "Edit"})
    for path, first, last in state["ranges"]:
        call("script_read", ranged(path, first, last))


def again(way, call, state):
    for _ in range(2):
        if way == "lite":
            call("read", {"items": [f"{name}.{function}" for name, function in WANTED]})
        else:
            for name, function in WANTED:
                call("script_read", ranged(ROOT + name, *state["where"](name, function)))


def whole(way, call, state):
    if way == "lite":
        call("read", {"items": [f"{WHOLE}:1-400"]})
    else:
        call("script_read", {"target_file": "game." + ROOT + WHOLE, "datamodel_type": "Edit", "should_read_entire_file": True})


def functions(way, call, state):
    if way == "lite":
        call("read", {"items": LISTED})
    else:
        call("execute_luau", {"code": LIST_FUNCTIONS % json.dumps(LISTED), "datamodel_type": "Edit"})


def edit(way, call, state):
    if way == "lite":
        call("run", {"code": "return " + ", ".join(f'edit("{ROOT}{name}",{{{{"{old}","{new}"}}}})' for name, old, new in EDITS)})
        state["check"]({name: new for name, _, new in EDITS})
        call("call", {"name": "undo", "arguments": {"steps": len(EDITS)}})
    else:
        for back in (False, True):
            for name, old, new in EDITS:
                old, new = (new, old) if back else (old, new)
                call("multi_edit", {"file_path": f"game.{ROOT}{name}", "datamodel_type": "Edit", "edits": [{"old_string": old, "new_string": new}]})
            if not back:
                state["check"]({name: new for name, _, new in EDITS})
    state["check"]({name: old + "\n" for name, old, _ in EDITS})


def image(way, call, state):
    if way == "lite":
        call("call", {"name": "uses", "arguments": {"id": IMAGE}})
        call("call", {"name": "swap", "arguments": {"old": IMAGE, "new": IMAGE_NEW}})
    else:
        call("execute_luau", {"code": FIND_IMAGE % (IMAGE, IMAGE), "datamodel_type": "Edit"})
        call("execute_luau", {"code": SWAP_IMAGE % (IMAGE, IMAGE, IMAGE_NEW, IMAGE, IMAGE, IMAGE_NEW), "datamodel_type": "Edit"})


def compare(way, call, state):
    if way == "lite":
        call("compare", {"pairs": PAIRS})
    else:
        for pair in PAIRS:
            for near in (1.0, 0.4):
                for name in pair:
                    middle, radius = state["box"](name)
                    call("screen_capture", photo(*jobs.aim(middle, "corner", radius, near)))


def spots(way, call, state):
    if way == "lite":
        call("shot", {"views": [[*camera, *target] for camera, target in SPOTS]})
    else:
        for camera, target in SPOTS:
            call("screen_capture", photo(camera, target))


def pile(way, call, state):
    if way == "lite":
        groups, name = {}, ""
        for line in call("call", {"name": "model", "arguments": {"action": "look", "target": "Workspace.Pile"}}).split("\n"):
            if line.startswith("  "):
                groups.setdefault(name, set()).add(line.split()[1])
            else:
                name = line.split(":")[0]
        plan = {g: {"name": n, "parts": NAMES[n]} for g, found in groups.items() for n in NAMES if set(NAMES[n]) == found}
        call("steps", {"steps": [{"tool": "model", "action": "name", "target": "Workspace.Pile", "groups": plan},
                                 {"tool": "model", "action": "fit", "target": "Workspace.Pile", "like": "Workspace.Olds"}]})
    else:
        call("execute_luau", {"code": SORT, "datamodel_type": "Edit"})
        for z in (-20, -27, -34):
            call("screen_capture", photo((0, 12, z + 13), (0, 3.5, z)))
        call("execute_luau", {"code": FINISH % json.dumps(NAMES), "datamodel_type": "Edit"})


def play(way, call, state):
    shots = [((0, 12, 46), (0, 2, 20)), ((-20, 12, 62), (-20, 2, 36)), ((20, 12, 78), (20, 2, 52))]
    if way == "lite":
        call("test", {"server": SERVER, "client": CLIENT, "shots": [[*camera, *target] for camera, target in shots]})
        return
    call("start_stop_play", {"is_start": True})
    state["ready"]()
    call("execute_luau", {"code": SERVER, "datamodel_type": "Server"})
    call("execute_luau", {"code": CLIENT, "datamodel_type": "Client"})
    for camera, target in shots:
        call("screen_capture", photo(camera, target, "Client"))
    call("get_console_output", {})
    call("start_stop_play", {"is_start": False})


def shuffle(seed):
    """Other scripts, functions, models and places for another round."""
    import random

    import bench_place

    rng, names = random.Random(seed), [name for name in bench_place.scripts(seed) if "." in name]
    sources = bench_place.scripts(seed)
    LISTED[:] = rng.sample(names, 8)
    globals()["WHOLE"] = rng.choice(names)
    WANTED[:] = [(name, rng.choice(re.findall(r"^function M\.(\w+)", sources[name], re.M))) for name in rng.sample(names, 10)]
    words = rng.sample(list(TOPICS), 6)
    EDITS[:] = [(TOPICS[word][0], f"record.{word} += value", f"record.{word} += value * 2") for word in words]
    models = rng.sample(list(MODELS), 4)
    PAIRS[:] = [[f"Workspace.Olds.{a}", f"Workspace.Olds.{b}"] for a, b in (models[:2], models[2:])]
    SPOTS[:] = [((x + rng.randint(-6, 6), rng.randint(14, 24), z + 24), (x, 2, z)) for z in (20, 36, 52) for x in (-20, 20)]


JOBS = {
    "Load the Studio Lite skill": skill,
    "Find the code about 10 topics": topics, "Read 10 functions, later again": again, "Read one script top to bottom": whole, "List the functions of 8 scripts": functions,
    "Change 6 scripts and undo it": edit, "Replace an image in 12 objects and 3 scripts": image, "Compare 2 pairs of models up close": compare, "Look at 6 places on the map": spots,
    "Sort, name and size 58 loose parts": pile, "Play test with 3 pictures": play,
}
REBUILD = (image, pile)
