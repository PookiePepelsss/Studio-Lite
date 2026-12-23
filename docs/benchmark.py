"""Same jobs, before and after: Roblox's Studio MCP, an older Studio Lite, and this one. Needs Studio open with a place.

python docs/benchmark.py --topics "playtime save" "vending coins" --pair RS.Blocks.a RS.Blocks.b [--old folder of an older Studio Lite]

Reading: every version ends up with the same code. The older ways search the rarest word, then fetch exactly the
lines that this version picked, which is kinder to them than real use (nobody guesses the right lines at once).
Pictures: both objects from the same side plus a close-up of each. Text counts as characters / 4, pictures as
width x height / 750. Input and output are both counted; the fixed cost of tool lists is not."""

import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("STUDIO_LITE_QUIET", "1")

import jobs  # noqa: E402
import reader  # noqa: E402
from core import studio  # noqa: E402


def cost(sent, content):
    from PIL import Image

    total = len(json.dumps(sent)) / 4
    for part in content:
        if part["type"] == "text":
            total += len(part["text"]) / 4
        else:
            width, height = Image.open(io.BytesIO(base64.b64decode(part["data"]))).size
            total += width * height / 750
    return total


class Old:
    """An older Studio Lite in its own process, so nothing of this version is used."""

    CODE = "import sys,json;sys.path.insert(0,sys.argv[1]);import server;print('\\n@@'+json.dumps(server.HANDLERS[sys.argv[2]](json.loads(sys.stdin.read()))))"

    def __init__(self, folder):
        self.folder = folder

    def call(self, name, arguments):
        done = subprocess.run([sys.executable, "-c", self.CODE, self.folder, name], input=json.dumps(arguments), capture_output=True, text=True, encoding="utf-8", timeout=120)
        if "@@" not in done.stdout:
            raise RuntimeError(done.stderr[-500:])
        return json.loads(done.stdout.split("@@", 1)[1])["content"]


def read_jobs(topics, studio_id, old):
    if os.path.exists(reader.SHOWN):
        os.remove(reader.SHOWN)
    rows = []
    for topic in topics:
        sent = {"items": ["?" + topic]}
        answer = reader.tool_read(sent)["content"]
        ranges, path = [], ""
        for name, first, last in re.findall(r"^== (.*):(\d+)-(\d+)(?=$| unchanged)", answer[0]["text"], re.M):
            path = name or path
            ranges.append((path, int(first), int(last)))
        word = topic.split()[0]
        row = {"job": "read: " + topic, "now": (cost(sent, answer), 1)}
        sent = {"query": word, "datamodel_type": "Edit"}
        total, calls = cost(sent, studio.call("script_grep", sent, studio_id)["content"]), 1
        for path, first, last in ranges:
            sent = {"target_file": "game." + path, "datamodel_type": "Edit", "should_read_entire_file": False, "start_line_one_indexed": first, "end_line_one_indexed_inclusive": last}
            result = studio.call("script_read", sent, studio_id)
            if result.get("isError"):
                raise RuntimeError(str(result)[:300])
            total, calls = total + cost(sent, result["content"]), calls + 1
        row["mcp"] = (total, calls)
        if old:
            search = {"pattern": word}
            code = {"code": "return " + ", ".join(f'lines("{path}",{first},{last})' for path, first, last in ranges), "max_chars": 60000}
            row["old"] = (cost(search, old.call("search", search)) + cost(code, old.call("run", code)), 2)
        rows.append(row)
    return rows


def picture_job(pair, studio_id, old):
    sent = {"pairs": [pair]}
    row = {"job": "compare two models up close", "now": (cost(sent, jobs.tool_compare(sent)["content"]), 1)}
    names = "{" + ",".join(json.dumps(re.sub(r"^RS\.", "ReplicatedStorage.", p)) for p in pair) + "}"
    helper = 'local function path(v) local n = game for _, k in v:split(".") do n = n:FindFirstChild(k) or game:GetService(k) end return n end local V3 = Vector3.new local function j(v) return game:GetService("HttpService"):JSONEncode(v) end\n'
    sent = {"code": helper + jobs.STAGE % (names, "true"), "datamodel_type": "Edit"}
    answer = studio.call("execute_luau", sent, studio_id)["content"]
    total, calls = cost(sent, answer), 1
    boxes = json.loads(re.search(r"\[\[.*?\]\]", answer[0]["text"]).group(0))
    try:
        for near in (1.0, 0.4):
            for box in boxes:
                camera, target = jobs.aim(box, "corner", box[3], near)
                sent = {"capture_id": "bench", "datamodel_type": "Edit", "camera_position": camera, "look_at_position": target}
                total, calls = total + cost(sent, studio.call("screen_capture", sent, studio_id)["content"]), calls + 1
    finally:
        sent = {"code": jobs.CLEAR, "datamodel_type": "Edit"}
        total, calls = total + cost(sent, studio.call("execute_luau", sent, studio_id)["content"]), calls + 1
    row["mcp"] = (total, calls)
    if old:
        sent = {"items": pair, "width": 750}
        row["old"] = (cost(sent, old.call("compare", sent)), 1)
    return [row]


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--topics", nargs="*", default=[])
    options.add_argument("--pair", nargs=2)
    options.add_argument("--old")
    given = options.parse_args()
    studio_id, old = studio.pick(None), Old(os.path.abspath(given.old)) if given.old else None
    rows = read_jobs(given.topics, studio_id, old) + (picture_job(given.pair, studio_id, old) if given.pair else [])
    kinds = ["mcp"] + (["old"] if old else []) + ["now"]
    print("job | " + " | ".join(f"{kind} tokens, calls" for kind in kinds))
    for row in rows:
        print(row["job"], *(f"{row[kind][0]:,.0f}, {row[kind][1]}" for kind in kinds), sep=" | ")
    print("total", *(f"{sum(row[kind][0] for row in rows):,.0f}, {sum(row[kind][1] for row in rows)}" for kind in kinds), sep=" | ")


if __name__ == "__main__":
    main()
