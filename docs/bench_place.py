"""Fills an empty baseplate with an always identical test game for docs/benchmark.py: 202 scripts, 18 models and a pile of loose parts.

python docs/bench_place.py   (refuses to run in a place that already has scripts)"""

import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("STUDIO_LITE_QUIET", "1")

from core import run_luau, send_string, studio  # noqa: E402

SYSTEMS = {
    "Combat": ["DamageService", "DodgeService", "ProjectileService", "StatusEffects"], "Economy": ["ShopService", "TradeService", "GamepassService", "AuctionService"],
    "World": ["WeatherService", "DoorService", "ChestService", "SpawnService"], "Players": ["PartyService", "FriendService", "SettingsService", "BadgeService"],
    "Pets": ["EggService", "PetFollow", "PetLevels"], "Rewards": ["DailyReward", "QuestService", "CodeService"], "Movement": ["Sprint", "Climb", "Swim"],
    "Ui": ["RewardMenu", "EggMenu", "Hud", "ShopMenu", "TradeMenu"], "Data": ["PlayerData", "Leaderboard"],
}
MORE = ["Farm", "Mine", "Forge", "Harbor", "Guild", "Arena", "Garden", "Kitchen", "Library", "Market", "Tower", "Dungeon",
        "Stable", "Workshop", "Museum", "Theater", "Festival", "Railway", "Bakery", "Quarry", "Temple", "Airship", "Aquarium", "Laboratory"]
ROLES = ["Service", "Handler", "Rules", "Storage", "Menu", "Effects", "Sync"]
for _place in MORE:
    SYSTEMS[_place] = [_place + role for role in ROLES]
VERBS = ["open", "close", "apply", "remove", "update", "validate", "collect", "assign", "notify", "schedule", "measure", "restore"]
NOUNS = ["Session", "Entry", "Target", "Request", "Slot", "Record", "Listener", "Timer", "Queue", "Limit"]
FILLER = """function M.{name}(player: Player, amount: number): boolean
\tlocal {noun} = active[player]
\tif not {noun} or amount <= 0 then
\t\treturn false
\tend
\tlocal limit = {noun}.limit or {a}
\tif amount > limit then
\t\twarn("{name} over the limit", player.Name, amount)
\t\treturn false
\tend
\tfor index, entry in {noun}.entries do
\t\tif entry.id == amount then
\t\t\tentry.count += {b}
\t\t\tentry.changedAt = os.clock()
\t\t\tactive[player].last = index
\t\tend
\tend
\t{noun}.total = math.clamp({noun}.total + amount * {b}, 0, {c})
\tM.changed:Fire(player, {noun}.total)
\treturn true
end
"""
FEATURES = {
    "Data.PlayerData": """function M.load(player: Player): any
\tlocal ok, saved = pcall(store.GetAsync, store, "player_" .. player.UserId)
\tlocal record = if ok and type(saved) == "table" then saved else {}
\trecord.coins = tonumber(record.coins) or 0
\trecord.streak = tonumber(record.streak) or 0
\trecord.streakAt = tonumber(record.streakAt) or 0
\tactive[player] = record
\treturn record
end
""",
    "Rewards.DailyReward": """function M.claim(player: Player): number
\tlocal record = active[player]
\tif not record or os.time() - record.streakAt < 72000 then
\t\treturn 0
\tend
\tif os.time() - record.streakAt > Config.STREAK_RESET then
\t\trecord.streak = 0
\tend
\trecord.streak += 1
\trecord.streakAt = os.time()
\tlocal reward = math.min(record.streak, 7) * 50
\trecord.coins += reward
\treturn reward
end
""",
    "Ui.RewardMenu": """function M.showStreak(player: Player, streak: number)
\tlocal gui = player:WaitForChild("PlayerGui"):FindFirstChild("RewardMenu")
\tif gui then
\t\tgui.Title.Text = `Day {streak} streak`
\tend
end
""",
    "Pets.EggService": """function M.hatch(player: Player, egg: string): string?
\tlocal luck = 1 + M.hatchLuck(player)
\tlocal roll = math.random() / luck
\tfor _, pet in Config.EGGS[egg] or {} do
\t\troll -= pet.chance
\t\tif roll <= 0 then
\t\t\treturn pet.name
\t\tend
\tend
\treturn nil
end
function M.hatchLuck(player: Player): number
\treturn if player:GetAttribute("LuckPass") then Config.HATCH_LUCK else 0
end
""",
    "Ui.EggMenu": """function M.playHatch(player: Player, pet: string)
\tlocal gui = player:WaitForChild("PlayerGui"):FindFirstChild("EggMenu")
\tif gui then
\t\tgui.Result.Text = `You hatched {pet}`
\tend
end
""",
    "Movement.Sprint": """function M.drain(player: Player, delta: number): number
\tlocal record = active[player]
\trecord.stamina = math.max(0, record.stamina - Config.STAMINA_DRAIN * delta)
\tif record.stamina == 0 then
\t\tplayer:SetAttribute("Sprinting", false)
\tend
\treturn record.stamina
end
""",
    "Combat.DodgeService": """function M.dodge(player: Player): boolean
\tlocal record = active[player]
\tif not record or record.stamina < 25 then
\t\treturn false
\tend
\trecord.stamina -= 25
\treturn true
end
""",
    "Ui.Hud": """function M.showStamina(player: Player, stamina: number)
\tlocal gui = player:WaitForChild("PlayerGui"):FindFirstChild("Hud")
\tif gui then
\t\tgui.Stamina.Size = UDim2.fromScale(stamina / 100, 1)
\tend
end
""",
}
# More topics: the word, and the three scripts that hold a function about it.
TOPICS = {
    "bounty": ("Guild.GuildService", "Arena.ArenaHandler", "Market.MarketMenu"), "parry": ("Arena.ArenaRules", "Dungeon.DungeonHandler", "Arena.ArenaEffects"),
    "lantern": ("Mine.MineService", "Quarry.QuarryHandler", "Mine.MineMenu"), "curse": ("Temple.TempleRules", "Tower.TowerHandler", "Temple.TempleEffects"),
    "saddle": ("Stable.StableService", "Railway.RailwayHandler", "Stable.StableMenu"), "recipe": ("Kitchen.KitchenRules", "Bakery.BakeryHandler", "Bakery.BakeryMenu"),
    "ticket": ("Theater.TheaterService", "Festival.FestivalHandler", "Festival.FestivalMenu"),
}
GAIN = """function M.gain{Word}(player: Player, value: number): number
\tlocal record = active[player]
\tif not record or record.{word} >= Config.{WORD}_MAX then
\t\treturn 0
\tend
\trecord.{word} += value
\trecord.{word}At = os.time()
\treturn record.{word}
end
"""
SPEND = """function M.spend{Word}(player: Player, value: number): boolean
\tlocal record = active[player]
\tif not record or record.{word} < value then
\t\treturn false
\tend
\trecord.{word} -= value
\treturn true
end
"""
SHOW = """function M.show{Word}(player: Player, value: number)
\tlocal gui = player:WaitForChild("PlayerGui"):FindFirstChild("{Word}")
\tif gui then
\t\tgui.Label.Text = `{Word}: {{value}}`
\tend
end
"""
for _word, _homes in TOPICS.items():
    for _home, _text in zip(_homes, (GAIN, SPEND, SHOW)):
        FEATURES[_home] = _text.format(word=_word, Word=_word.capitalize(), WORD=_word.upper())
CONFIG = """--!strict
return table.freeze({
\tSTREAK_RESET = 172800,
\tHATCH_LUCK = 0.5,
\tSTAMINA_DRAIN = 12,
@@\tEGGS = { basic = { { name = "Cat", chance = 0.7 }, { name = "Fox", chance = 0.3 } } },
})
"""
CONFIG = CONFIG.replace("@@", "".join(f"\t{word.upper()}_MAX = {20 + 5 * n},\n" for n, word in enumerate(TOPICS)))
IMAGE, IMAGE_NEW = "7051234567", "7059876543"
ICON = """function M.icon(): string
\treturn "rbxassetid://%s"
end
""" % IMAGE
MAIN = """local M = require(script.Parent.Rewards.DailyReward)
workspace:SetAttribute("Coins", 0)
workspace:SetAttribute("Ready", type(M.claim) == "function")
print("test game ready")
"""
# name: parts of (shape, size, position over the floor, colour, name)
MODELS = {
    "chair": [("Block", (3, .4, 3), (0, 2, 0), "8e654b", "Seat"), ("Block", (3, 3, .4), (0, 3.6, 1.3), "7a4f35", "Back"), ("Block", (.4, 2, .4), (-1.2, 1, -1.2), "5f3a1c", "LegA"), ("Block", (.4, 2, .4), (1.2, 1, -1.2), "5f3a1c", "LegB"), ("Block", (.4, 2, .4), (0, 1, 1.2), "5f3a1c", "LegC")],
    "tableRound": [("Block", (6, .4, 4), (0, 3, 0), "8e654b", "Top"), ("Block", (.6, 3, .6), (-2.4, 1.5, 0), "5f3a1c", "LegA"), ("Block", (.6, 3, .6), (2.4, 1.5, 0), "5f3a1c", "LegB")],
    "lamp": [("Block", (2, .4, 2), (0, .2, 0), "4c4d50", "Foot"), ("Block", (.3, 5, .3), (0, 2.7, 0), "9a9fa3", "Pole"), ("Ball", (1.6, 1.6, 1.6), (0, 5.6, 0), "ffd58a", "Bulb")],
    "bed": [("Block", (4, 1, 8), (0, 1, 0), "7a4f35", "Frame"), ("Block", (3.8, .6, 7.6), (0, 1.7, 0), "f0665e", "Blanket"), ("Block", (3, .5, 1.4), (0, 2.1, 2.8), "ffffff", "Pillow"), ("Block", (4, 3, .4), (0, 1.9, 4), "7a4f35", "Headboard")],
    "crate": [("Block", (3, 3, 3), (0, 1.5, 0), "915734", "Box"), ("Block", (3.2, .4, 3.2), (0, 3, 0), "5f3a1c", "Lid"), ("Block", (3.2, .4, 3.2), (0, .2, 0), "5f3a1c", "Bottom")],
    "fountain": [("Block", (7, 1, 7), (0, .5, 0), "9a9fa3", "Basin"), ("Block", (6, .4, 6), (0, 1.1, 0), "5a9dcf", "Water"), ("Block", (1, 4, 1), (0, 2.6, 0), "9a9fa3", "Column"), ("Block", (3, .5, 3), (0, 4.6, 0), "9a9fa3", "Bowl")],
}
SHAPES = [("cabinet", 3, 4, 2, "8e654b"), ("shelf", 4, 5, 1, "7a4f35"), ("stool", 2, 2, 2, "915734"), ("bench", 6, 2, 2, "8e654b"), ("statue", 2, 6, 2, "9a9fa3"), ("oven", 3, 3, 3, "4c4d50"),
          ("sign", 3, 4, 1, "5f3a1c"), ("cart", 5, 3, 3, "7a4f35"), ("tent", 7, 5, 6, "c79a63"), ("well", 4, 4, 4, "797979"), ("mailbox", 1.5, 4, 2, "c43a3a"), ("bath", 6, 2, 3, "eef6fa")]
for _name, _w, _h, _d, _c in SHAPES:
    MODELS[_name] = [("Block", (_w, _h * .2, _d), (0, _h * .1, 0), "4c4d50", "Base"), ("Block", (_w * .8, _h * .6, _d * .8), (0, _h * .5, 0), _c, "Body"), ("Block", (_w, _h * .2, _d), (0, _h * .9, 0), _c, "Top")]
BUILD = """
local data = HttpService:JSONDecode(%s)
for _, d in SSS:GetDescendants() do if d:IsA("LuaSourceContainer") and not d:GetAttribute("Bench") then error("this place has scripts, use an empty baseplate") end end
for _, d in SSS:GetChildren() do d:Destroy() end
for name, source in data.scripts do
	local at, parts = SSS, name:split(".")
	for i = 1, #parts - 1 do local f = at:FindFirstChild(parts[i]) or Instance.new("Folder") f.Name = parts[i] f.Parent = at at = f end
	local s = Instance.new(if name == "Main" then "Script" else "ModuleScript") s.Name = parts[#parts] s.Source = source s:SetAttribute("Bench", true) s.Parent = at
end
for _, n in { "Olds", "Pile" } do local f = workspace:FindFirstChild(n) if f then f:Destroy() end end
local olds, pile = Instance.new("Folder"), Instance.new("Folder") olds.Name = "Olds" pile.Name = "Pile"
local column, number = 0, 0
for _, name in data.order do
	local model = Instance.new("Model") model.Name = name
	local base = V3((column %% 6) * 14 - 35, 0, 20 + column // 6 * 16)
	local root = Instance.new("Part") root.Name = "Root" root.Size = Vector3.one root.Transparency = 1 root.Anchored = true root.Position = base + V3(0, .5, 0) root.Parent = model model.PrimaryPart = root
	for _, p in data.models[name] do
		local part = Instance.new("Part") part.Shape = (Enum.PartType :: any)[p[1]] part.Size = V3(unpack(p[2])) part.Position = base + V3(unpack(p[3])) part.Color = Color3.fromHex(p[4]) part.Material = Enum.Material.SmoothPlastic part.Anchored = true part.Name = p[5] part.TopSurface = Enum.SurfaceType.Smooth part.BottomSurface = Enum.SurfaceType.Smooth part.Parent = model
		local new = part:Clone() new:ClearAllChildren() number += 1 new.Name = f("Part%%02d", number) new.Size = part.Size * .4 new.Position = V3((column %% 6) * 6 - 15, 3, -20 - column // 6 * 7) + V3(unpack(p[3])) * .4 new.Color = Color3.fromHex("a3a2a5") new.Parent = pile
	end
	if column < 12 then local image = Instance.new("Decal") image.Texture = "rbxassetid://" .. data.image image.Parent = model:FindFirstChild(data.models[name][1][5]) end
	model.Parent = olds column += 1
end
olds.Parent = workspace pile.Parent = workspace
return "ok " .. number"""


def lock():
    """Ties everything in this process to the one open unsaved place, so a real game in another window can never be touched."""
    ids, listing = studio.list_ids()
    rows = json.loads(listing[listing.index("{") : listing.rindex("}") + 1])["studios"]
    empty = [row["id"] for row in rows if not row.get("placeId") and "placeId" not in (row.get("name") or "") and not row.get("persistedToCloud")]
    if len(empty) != 1:
        raise SystemExit(f"open exactly one new Baseplate (found {len(empty)})")
    ok, text, _ = run_luau("return game.PlaceId", studio_id=empty[0], exact=True)
    if not ok or text.strip() != "0":
        raise SystemExit("that place is saved to Roblox, use a new Baseplate")
    plain = studio.raw_call

    def raw_call(name, arguments, *rest, **more):
        if name != "list_roblox_studios" and arguments.get("studio_id") != empty[0]:
            raise RuntimeError(f"{name} was about to use another Studio, stopped")
        return plain(name, arguments, *rest, **more)

    studio.raw_call, studio.pick, studio.studio_id = raw_call, lambda *_, **__: empty[0], empty[0]
    return empty[0]


def scripts(seed=7):
    rng, out = random.Random(seed), {"Config": CONFIG, "Main": MAIN}
    for folder, names in SYSTEMS.items():
        for name in names:
            path, parts, used = f"{folder}.{name}", [], set()
            while len(parts) < 7:
                verb, noun = rng.choice(VERBS), rng.choice(NOUNS)
                if (verb, noun) not in used:
                    used.add((verb, noun))
                    parts.append(FILLER.format(name=verb + noun, noun=noun.lower(), a=rng.randint(5, 90), b=rng.randint(1, 9), c=rng.randint(200, 9000)))
            if name in ("ShopMenu", "TradeMenu", "Hud"):
                parts.append(ICON)
            if path in FEATURES:
                parts.insert(rng.randint(1, 5), FEATURES[path])
            head = '--!strict\nlocal Config = require(game:GetService("ServerScriptService").Config)\nlocal store: any = nil\nlocal active: { [Player]: any } = {}\nlocal M = { changed = Instance.new("BindableEvent") }\n\n'
            out[path] = head + "\n".join(parts) + "\nreturn M\n"
    return out


def build(studio_id=None, seed=7):
    made = scripts(seed)
    ref = send_string("bench", json.dumps({"scripts": made, "models": MODELS, "order": list(MODELS), "image": IMAGE}), studio_id)
    ok, text, _ = run_luau(BUILD % ref, studio_id=studio_id, exact=True)
    if not ok:
        raise RuntimeError(text)
    return len(made), sum(source.count("\n") for source in made.values())


if __name__ == "__main__":
    print("%d scripts, %d lines, %d models and %d loose parts" % (*build(lock()), len(MODELS), sum(map(len, MODELS.values()))))
