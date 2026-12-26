"""One play test for items: place, sit, hold and break them like a player would, with one picture sheet and one line per item.
How a game places and gives things is its own business: that Luau lives in the file named by "item_test" in config.json (see docs/setup.md)."""

import json
import os
import re
import time

import extras
import features
import jobs
from core import DATA, config, studio, text_of, text_result
from play import Session

GAP = 15
KEYS = ("One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")
STEPS = ("place", "sit", "hold", "break")
MEASURE = """
local function box(root)
	local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
	for _, p in root:GetDescendants() do
		if p:IsA("BasePart") and p.Transparency < 1 then
			local h, r = p.Size / 2, p.CFrame
			local reach = r.RightVector:Abs() * h.X + r.UpVector:Abs() * h.Y + r.LookVector:Abs() * h.Z
			low, high = low:Min(p.Position - reach), high:Max(p.Position + reach)
		end
	end
	if low.X > high.X then return nil end
	local c, s = (low + high) / 2, high - low
	return { c.X, c.Y, c.Z, s.X, s.Y, s.Z }
end
_G.slItems = _G.slItems or {}
"""
PLACE = """
local out = {}
for i, name in HttpService:JSONDecode(%s) do
	local x = (i - 1) * %d
	T.stand(x, -8)
	task.wait(0.2)
	local fine, made, why = pcall(T.place, name, x)
	if not fine then made, why = nil, made end
	local row = { ok = made ~= nil, why = tostring(why or "") }
	if made then
		task.wait(0.1)
		_G.slItems[i] = made
		row.box, row.seats = box(made), 0
		for _, d in made:GetDescendants() do if d:IsA("Seat") then row.seats += 1 end end
	end
	out[i] = row
end
return HttpService:JSONEncode(out)"""
SIT = """
local H, good, all = me.Character.Humanoid, 0, 0
for _, d in _G.slItems[%d]:GetDescendants() do
	if d:IsA("Seat") then
		all += 1
		d:Sit(H)
		local from = os.clock()
		repeat task.wait(0.05) until H.SeatPart == d or os.clock() - from > 1.5
		if H.SeatPart == d then good += 1 end
		if all < %d then H.Sit = false task.wait(0.3) T.stand(%d, -10) task.wait(1.2) end
	end
end
return good"""
HOLD = """
local tool = T.hold(%s)
task.wait(0.4)
local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
local handle = tool:FindFirstChild("Handle") or tool:FindFirstChildWhichIsA("BasePart", true)
for _, p in tool:GetDescendants() do
	if p:IsA("BasePart") and p.Transparency < 1 then
		local at, h = handle.CFrame:ToObjectSpace(p.CFrame), p.Size / 2
		local reach = at.RightVector:Abs() * h.X + at.UpVector:Abs() * h.Y + at.LookVector:Abs() * h.Z
		low, high = low:Min(at.Position - reach), high:Max(at.Position + reach)
	end
end
local s, r = high - low, me.Character:GetPivot()
local a, b = r * Vector3.new(2.3, 1.1, -4.5), r * Vector3.new(0.4, 0.3, 0)
return HttpService:JSONEncode({ s.X, s.Y, s.Z, a.X, a.Y, a.Z, b.X, b.Y, b.Z, me.Character:IsAncestorOf(tool) and 1 or 0 })"""
AIM = """
local made, eye = _G.slItems[%d], Vector3.new(%f, %f, %f)
local middle, size = Vector3.new(%f, %f, %f), Vector3.new(%f, %f, %f)
local rules = RaycastParams.new()
local seen = {}
for _, d in { made, unpack(made:GetDescendants()) } do if d:IsA("BasePart") and d.Transparency < 1 then seen[#seen + 1] = d end end
rules.FilterType = Enum.RaycastFilterType.Include
rules.FilterDescendantsInstances = seen
for _, y in { 0, 0.35, -0.35, 0.48, -0.48 } do for _, x in { 0, 0.25, -0.25, 0.45, -0.45 } do for _, z in { 0, -0.4, 0.4 } do
	local spot = middle + Vector3.new(size.X * x, size.Y * y, size.Z * z)
	local hit = workspace:Raycast(eye, (spot - eye) * 1.2, rules)
	if hit then return HttpService:JSONEncode({ hit.Position.X, hit.Position.Y, hit.Position.Z }) end
end end end
return HttpService:JSONEncode({})"""
CAMERA = """
local R, C = game:GetService("RunService"), workspace.CurrentCamera
pcall(function() R:UnbindFromRenderStep("StudioLiteCam") end)
local at, target = Vector3.new(%f, %f, %f), Vector3.new(%f, %f, %f)
R:BindToRenderStep("StudioLiteCam", 3000, function() C.CameraType = Enum.CameraType.Scriptable C.CFrame = CFrame.lookAt(at, target) end)
task.wait(0.3)
return C.ViewportSize.X .. " " .. C.ViewportSize.Y"""


def hooks():
    """The game's own Luau: a chunk that returns a table with start, stand, place, hold, clear, have, give and key."""
    path = os.path.expanduser(str(config().get("item_test") or os.path.join(DATA, "item_test.luau")))
    if not os.path.isfile(path):
        raise RuntimeError(f"item tests need {path}: Luau returning a table with start, stand, place, hold, clear, have, give, key (docs/setup.md)")
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def words(row, item, wanted, said):
    """One item's line."""
    out = []
    if "place" in wanted:
        size = row.get("box")
        out.append("placed " + " x ".join(f"{v:.2f}" for v in size[3:]) if row["ok"] and size else "placed, nothing visible" if row["ok"] else "NOT PLACED " + row["why"][:120])
    return f"{item}: " + ", ".join(out + said)


def quiet_errors(text, ignore):
    """New console lines that are not on the game's own list of harmless ones."""
    lines = [line for line in text.splitlines()[1:] if line.strip() and not any(re.search(pattern, line) for pattern in ignore)]
    return lines


def tool_item(arguments):
    started = time.time()
    items = [arguments["items"]] if isinstance(arguments.get("items"), str) else list(arguments.get("items") or [])
    items, late = items[:8], items[8:]
    wanted = [step for step in STEPS if step in (arguments.get("do") or STEPS)]
    if not items or not wanted:
        return text_result(f"item needs items, and do from {', '.join(STEPS)}", True)
    if wanted != ["hold"] and "place" not in wanted:
        wanted.insert(0, "place")
    studio_id = studio.pick(arguments.get("studio_id"))
    table = "local T = (function()\n" + hooks() + "\nend)()\n" + MEASURE
    cells, said, rows = [], [[] for _ in items], [{"ok": False, "why": ""} for _ in items]

    def shoot(camera, target, label):
        shot = extras.picture(studio_id, "Client", camera, target)
        side = min(shot.size)
        left, top = (shot.width - side) // 2, (shot.height - side) // 2
        cells.append((shot.crop((left, top, left + side, top + side)).resize((420, 420)), label))

    with Session("Item", studio_id, wait=float(arguments.get("wait", 2))) as game:
        def server(code, timeout=30):
            return game.server(table + code, timeout)

        features.tool_console({"errors_only": True, "studio_id": studio_id})
        about = json.loads(server(f"return HttpService:JSONEncode(T.start({len(items)}, {GAP}))"))
        if "place" in wanted:
            rows = json.loads(server(PLACE % (jobs.long_string(json.dumps(items)), GAP), 60))
            server(f"T.stand({-GAP}, -14) return 1")
            for item, row in zip(items, rows):
                if row.get("box"):
                    box, far = row["box"], max(row["box"][3:]) * 0.5 + 0.8
                    for label, (dx, dy, dz) in (("", (-0.62, 0.45, -1)), (" behind", (0.62, 0.45, 1)))[: 2 if len(items) < 5 else 1]:
                        reach = far * 2.1
                        shoot([box[0] + dx * reach, box[1] + dy * reach, box[2] + dz * reach], box[:3], item + label)
        for n, (item, row) in enumerate(zip(items, rows)):
            x = n * GAP
            try:
                if "sit" in wanted and row.get("seats"):
                    good = int(server(SIT % (n + 1, row["seats"], x), 30))
                    said[n].append(f"sat on {good} of {row['seats']} seats" + ("" if good == row["seats"] else " PROBLEM"))
                    box = row["box"]
                    shoot([box[0] - 4, box[1] + 3.5, box[2] - 8], [box[0], box[1] + 0.8, box[2]], item + " sitting")
                    server(f"me.Character.Humanoid.Sit = false task.wait(0.2) T.stand({x}, -10) return 1")
                if "hold" in wanted:
                    held = json.loads(server(f"T.stand({-GAP}, -14) " + HOLD % jobs.long_string(item)))
                    said[n].append("held " + " x ".join(f"{v:.2f}" for v in held[:3]) + ("" if held[9] else " FELL OUT OF THE HAND"))
                    shoot(held[3:6], held[6:9], item + " held")
                    server("T.clear() return 1")
            except RuntimeError as error:
                said[n].append("ERROR " + str(error).replace("\n", " ")[:160])
                server("T.clear() return 1")
        if "break" in wanted and any(row["ok"] for row in rows):
            key = server("T.give(T.breaker, 1) task.wait(0.4) return tostring(T.key(T.breaker))")
            if key not in KEYS:
                raise RuntimeError(f"no hotbar key for the breaking tool, T.key said {key}")
            in_hand = 'local t = me.Character:FindFirstChildWhichIsA("Tool") return tostring(t ~= nil and t.Name == T.breaker)'
            for _ in range(4):
                game.press("key " + key, "wait 0.7")
                if server(in_hand) == "true":
                    break
            else:
                raise RuntimeError("the breaking tool does not get into the hand with key " + key)
            for n, (item, row) in enumerate(zip(items, rows)):
                if not row.get("box"):
                    continue
                box, x = row["box"], n * GAP
                near = box[2] - box[5] / 2
                had = int(server(f"T.stand({x}, {near - about['z'] - 3.2:.2f}) return T.have({jobs.long_string(item)})"))
                eye = (box[0] + 0.6, box[1] + 1.5, near - 5.5)
                aim = json.loads(server(AIM % (n + 1, *eye, *box)))
                if not aim:
                    said[n].append("NOTHING TO HIT, mouse rays pass through it")
                    continue
                wide, high = (float(v) for v in game.client(CAMERA % (*eye, *aim)).split())
                spot = f"{wide / 2:.0f} {high / 2 - about.get('mouseUp', 0):.0f}"
                began = time.time()
                game.press("move " + spot, "wait 0.15", "down " + spot)
                try:
                    gone = server(f"local from = os.clock() repeat task.wait(0.05) until _G.slItems[{n + 1}].Parent == nil or os.clock() - from > {float(arguments.get('break_limit', 12))} return tostring(_G.slItems[{n + 1}].Parent == nil)", 30)
                finally:
                    game.press("up " + spot)
                if gone == "true":
                    more = int(server(f"local from = os.clock() repeat task.wait(0.1) until T.have({jobs.long_string(item)}) > {had} or os.clock() - from > 2 return T.have({jobs.long_string(item)})")) - had
                    said[n].append(f"broke in {time.time() - began:.1f} s, " + (f"{more} back in the bag" if more else "NOTHING CAME BACK"))
                else:
                    said[n].append("DID NOT BREAK")
        console = text_of(features.tool_console({"errors_only": True, "studio_id": studio_id}))
    errors = quiet_errors(console, about.get("ignore") or [])
    lines = [words(row, item, wanted, more) for item, row, more in zip(items, rows, said)]
    lines.append((f"{len(errors)} console problems:\n" + "\n".join(errors)[:1500] if errors else "no errors") + f" ({time.time() - started:.0f} s)")
    if late:
        lines.append("NOT TESTED, 8 at a time: " + ", ".join(late))
    content = [{"type": "text", "text": "\n".join(lines)}]
    if cells:
        page = jobs.page_of(cells, min(4, len(cells)), 420)
        if arguments.get("file"):
            page.save(os.path.abspath(arguments["file"]))
        content.append(extras.encode(page))
    return {"content": content, "isError": False}
