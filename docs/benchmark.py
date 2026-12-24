"""The same jobs with Roblox's Studio MCP and with Studio Lite. Needs one Studio open.

In an empty baseplate:  python docs/bench_place.py  and then  python docs/benchmark.py --baseplate 3   (3 runs of every job in bench_jobs.py)
In your own place:      python docs/benchmark.py --topics "playtime save" "vending coins" --pair Workspace.A Workspace.B

Both ways must end with the same result. The Studio MCP is given the right line numbers and ready-made scripts for free, which is
kinder to it than real use. Text counts as characters / 4, pictures as width x height / 750, input and output are both counted.
The fixed cost of tool lists is not. Studio MCP always sends full-size pictures; Studio Lite shrinks them."""

import argparse
import base64
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
os.environ.setdefault("STUDIO_LITE_QUIET", "1")

import reader  # noqa: E402
import server  # noqa: E402
from core import long_string, run_luau, studio  # noqa: E402

WAYS = {"mcp": "Studio MCP", "lite": "Studio Lite"}


def cost(content):
    """(text tokens, picture tokens) of an answer."""
    from PIL import Image

    text = pictures = 0
    for part in content:
        if part["type"] == "text":
            text += len(part["text"]) / 4
        else:
            width, height = Image.open(io.BytesIO(base64.b64decode(part["data"]))).size
            pictures += width * height / 750
    return text, pictures


class Runner:
    """Does one job one way and adds up what went in and out."""

    def __init__(self, way, studio_id):
        self.way, self.studio_id = way, studio_id
        self.text = self.pictures = self.calls = self.seconds = 0

    def call(self, name, arguments):
        begun = time.time()
        result = studio.call(name, arguments, self.studio_id) if self.way == "mcp" else server.HANDLERS[name](json.loads(json.dumps(arguments)))
        self.seconds += time.time() - begun
        if result.get("isError"):
            raise RuntimeError(f"{self.way} {name}: " + str(result["content"])[:600])
        text, pictures = cost(result["content"])
        self.text += len(json.dumps(arguments)) / 4 + text
        self.pictures += pictures
        self.calls += 1
        return "\n".join(part["text"] for part in result["content"] if part["type"] == "text")

    def wait(self, ready):
        """Waiting for the player to join is part of the job; Studio Lite's own waiting is inside its call."""
        begun = time.time()
        ready()
        self.seconds += time.time() - begun

    def row(self):
        return {"text": round(self.text), "pictures": round(self.pictures), "calls": self.calls, "seconds": round(self.seconds, 1)}


def forget():
    """Every run starts as if nothing had been shown yet."""
    server.answers.clear()
    if os.path.exists(reader.SHOWN):
        os.remove(reader.SHOWN)


def baseplate(runs, studio_id, only, seed=None):
    import bench_jobs
    import bench_place
    import play

    def luau(code):
        ok, text, _ = run_luau(code, studio_id=studio_id, exact=True)
        if not ok:
            raise RuntimeError(text)
        return text.strip()

    def check(wanted):
        plan = {bench_jobs.ROOT + name: line for name, line in wanted.items()}
        missing = luau('local o = {} for name, line in HttpService:JSONDecode(%s) do if not path(name).Source:find(line, 1, true) then o[#o + 1] = name end end return "missing " .. table.concat(o, " ")' % long_string(json.dumps(plan)))
        if missing != "missing":
            raise RuntimeError("the edit did not arrive: " + missing)

    def ready():
        for _ in range(40):
            if "Client" in str(studio.raw_call("list_roblox_studios", {})):
                break
            time.sleep(0.5)
        time.sleep(3)

    if seed is not None:
        bench_jobs.shuffle(seed)
    seed = 7 if seed is None else seed
    sources, boxes = bench_place.scripts(seed), {}

    def where(name, function):
        return next((a, b) for n, a, b in reader.functions(sources[name].split("\n")) if n == "M." + function)

    def box(name):
        if name not in boxes:
            boxes[name] = json.loads(luau(f'local c, s = path("{name}"):GetBoundingBox() return j({{ {{ c.X, c.Y, c.Z }}, s.Magnitude / 2 }})'))
        return boxes[name]

    def outcome(job):
        if job is bench_jobs.image:
            return luau(f'local n = 0 for _, d in workspace.Olds:GetDescendants() do if d:IsA("Decal") and d.Texture:find("{bench_jobs.IMAGE_NEW}") then n += 1 end end for _, d in SSS:GetDescendants() do if d:IsA("LuaSourceContainer") then if d.Source:find("{bench_jobs.IMAGE}") then n -= 100 elseif d.Source:find("{bench_jobs.IMAGE_NEW}") then n += 1 end end end return n')
        if job is bench_jobs.pile:
            return luau("""local out = {} for name in HttpService:JSONDecode(%s) do local m = workspace.Pile[name] local low, high = Vector3.one * 1e9, -Vector3.one * 1e9
for _, p in m:GetChildren() do low = low:Min(p.Position - p.Size / 2) high = high:Max(p.Position + p.Size / 2) out[#out + 1] = name .. "." .. p.Name .. p.Color:ToHex() end
out[#out + 1] = f("%%s %%d %%.1f %%.1f %%.1f", name, #m:GetChildren(), high.X - low.X, high.Y - low.Y, high.Z - low.Z) end table.sort(out) return table.concat(out, " ")""" % long_string(json.dumps(bench_jobs.NAMES)))
        return None

    bench_place.build(studio_id, seed)
    state, table = {"check": check, "where": where, "box": box}, {}
    for title, job in bench_jobs.JOBS.items():
        if only and only.lower() not in title.lower():
            continue
        for _ in range(runs):
            seen = {}
            for way in ("lite", "mcp"):  # lite goes first: it finds the lines the Studio MCP is then given
                forget()
                if job in bench_jobs.REBUILD:
                    bench_place.build(studio_id, seed)
                if job is bench_jobs.play:
                    play.wait_stopped(studio_id)
                runner = Runner(way, studio_id)
                state["ready"] = lambda: runner.wait(ready)
                job(way, runner.call, state)
                table.setdefault(title, {}).setdefault(way, []).append(runner.row())
                seen[way] = outcome(job)
            if seen["lite"] != seen["mcp"]:
                raise RuntimeError(f"{title}: not the same result: {seen}")
    return table


def rounds(count, studio_id, file):
    """Many rounds, each in another generated game with other targets. Everything is added up; a round that breaks is reported, not hidden."""
    total, failed = {}, []
    for seed in range(100, 100 + count):
        try:
            table = baseplate(1, studio_id, None, seed)
        except Exception as error:
            failed.append(f"round {seed}: {str(error)[:300]}")
            print("FAILED", failed[-1], flush=True)
            continue
        for title, by in table.items():
            for way, rows in by.items():
                total.setdefault(title, {}).setdefault(way, []).extend(rows)
        done = {way: sum(row["text"] + row["pictures"] for by in total.values() for row in by[way]) for way in WAYS}
        print(f"round {seed - 99}/{count}: {done['mcp']:,} against {done['lite']:,}", flush=True)
        if file:
            with open(file, "w", encoding="utf-8") as handle:
                json.dump({"jobs": total, "failed": failed}, handle)
    print("job | " + " | ".join(f"{name}: text + pictures, calls, seconds" for name in WAYS.values()))
    add = lambda rows, key: sum(row[key] for row in rows)
    for title, by in total.items():
        print(title, *(f"{add(by[way], 'text'):,} + {add(by[way], 'pictures'):,}, {add(by[way], 'calls')}, {add(by[way], 'seconds'):.0f}" for way in WAYS), sep=" | ")
    for way, name in WAYS.items():
        text, pictures, calls, seconds = (sum(add(by[way], key) for by in total.values()) for key in ("text", "pictures", "calls", "seconds"))
        print(f"total {name}: {text + pictures:,} tokens ({text:,} text, {pictures:,} pictures), {calls:,} calls, {seconds:,.0f} seconds")
    print("failed rounds:", len(failed), *failed, sep="\n")


def own_place(topics, pair, studio_id):
    """Reading by topic and one picture comparison in the open place, one run."""
    table = {}
    for topic in topics:
        forget()
        lite, mcp = Runner("lite", studio_id), Runner("mcp", studio_id)
        answer, path = lite.call("read", {"items": ["?" + topic]}), ""
        mcp.call("script_grep", {"query": topic.split()[0], "datamodel_type": "Edit"})
        for name, first, last in re.findall(r"^== (.*):(\d+)-(\d+)$", answer, re.M):
            path = name or path
            mcp.call("script_read", {"target_file": "game." + path, "datamodel_type": "Edit", "should_read_entire_file": False, "start_line_one_indexed": int(first), "end_line_one_indexed_inclusive": int(last)})
        table["Read: " + topic] = {"mcp": [mcp.row()], "lite": [lite.row()]}
    if pair:
        lite = Runner("lite", studio_id)
        lite.call("compare", {"pairs": [pair]})
        table["Compare two models up close"] = {"lite": [lite.row()]}
    return table


def middle(rows, key):
    return sorted(row[key] for row in rows)[len(rows) // 2]


def report(table):
    print("job | " + " | ".join(f"{name}: text + pictures, calls, seconds" for name in WAYS.values()))
    for title, by in table.items():
        print(title, *(f"{middle(by[way], 'text'):,} + {middle(by[way], 'pictures'):,}, {middle(by[way], 'calls')}, {middle(by[way], 'seconds')}" for way in WAYS if way in by), sep=" | ")
    for way, name in WAYS.items():
        sums = {key: sum(middle(by[way], key) for by in table.values() if way in by) for key in ("text", "pictures", "calls", "seconds")}
        print(f"total {name}: {sums['text'] + sums['pictures']:,} tokens ({sums['text']:,} text, {sums['pictures']:,} pictures), {sums['calls']} calls, {sums['seconds']:.0f} seconds")


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--baseplate", type=int, metavar="RUNS")
    options.add_argument("--rounds", type=int, help="that many rounds, each in another generated game")
    options.add_argument("--only", help="only jobs with this text in their name")
    options.add_argument("--json", help="also write every run to this file")
    options.add_argument("--topics", nargs="*", default=[])
    options.add_argument("--pair", nargs=2)
    given = options.parse_args()
    if given.rounds:
        import bench_place

        return rounds(given.rounds, bench_place.lock(), given.json)
    if given.baseplate:
        import bench_place

        table = baseplate(given.baseplate, bench_place.lock(), given.only)
    else:
        table = own_place(given.topics, given.pair, studio.pick(None))
    report(table)
    if given.json:
        with open(given.json, "w", encoding="utf-8") as handle:
            json.dump(table, handle, indent=1)


if __name__ == "__main__":
    main()
