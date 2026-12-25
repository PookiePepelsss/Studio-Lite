"""Tests that need no Roblox Studio: python -m unittest discover tests"""

import inspect
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import core
import extras
import features
import itemtest
import jobs
import models
import pieces
import play
import quality
import reader
import server
import sl

SCRIPT = """--!strict
local M = {}
local function small() return 1 end
local function deep(x)
\tif x then
\t\treturn small()
\tend
\treturn 0
end
function M.go(a: number): number
\treturn deep(a)
end
M.late = function(b)
\treturn b
end
return M
"""


def answer(text, error=False):
    return {"content": [{"type": "text", "text": text}], "isError": error}


class FakeStudio:
    """Behaves like Studio: stopping takes a few looks, and starting while it still closes jams it."""

    def __init__(self, closing=3):
        self.mode, self.closing, self.left, self.log = "Edit", closing, 0, []

    def pick(self, wanted=None, refresh=False):
        return wanted or "one"

    def stopping(self, *_):
        self.left = max(0, self.left - 1)
        return self.left > 0

    def call(self, name, arguments, studio_id=None, timeout=0):
        self.log.append((name, arguments))
        if name == "get_studio_state":
            return answer(f"- Current Studio Mode: {self.mode}\n- Available DataModels: Edit")
        if name == "start_stop_play":
            if arguments["is_start"] and self.left:
                return answer("Start play hasn't finished yet", True)
            if not arguments["is_start"]:
                self.left = self.closing
            self.mode = "Play" if arguments["is_start"] else "Edit"
            return answer("ok")
        if name == "save_place":
            return answer('{"status":"Saved","version":7}')
        return answer("")


class Texts(unittest.TestCase):
    def test_answers_for_scripts_are_exact(self):
        body = "-1\n-1\n0.123456789"
        with mock.patch.object(core.studio, "call", lambda *a, **k: answer(f'{core.META_START}{{"ok":true}}{core.META_END}{body}')):
            self.assertEqual(sl.lua("return 1"), body)
            self.assertIn("(x2)", core.run_luau("return 1")[1])

    def test_failed_code_raises(self):
        with mock.patch.object(core.studio, "call", lambda *a, **k: answer(f'{core.META_START}{{"ok":false,"err":"bad"}}{core.META_END}')):
            with self.assertRaisesRegex(RuntimeError, "bad"):
                sl.lua("x")

    def test_long_string_survives_brackets(self):
        self.assertEqual(core.long_string("a]]b"), "[=[\na]]b]=]")

    def test_every_listed_tool_has_a_handler(self):
        for entry in server.TOOLS + server.RARE:
            self.assertIn(entry["name"], server.HANDLERS)

    def test_tool_list_stays_small(self):
        self.assertLess(len(json.dumps(server.TOOLS)) // 4, 1700)


class Reading(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.index = {}
        self.write("SSS.Shop", SCRIPT)
        self.write("SSS.Old.Shop2", SCRIPT)
        for patch in (mock.patch.object(features, "sync", lambda *_: (self.folder.name, self.index)), mock.patch.object(reader, "SHOWN", os.path.join(self.folder.name, "shown.json"))):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, path, source):
        with open(os.path.join(self.folder.name, path), "w", encoding="utf-8", newline="") as handle:
            handle.write(source)
        self.index[path] = {"path": path, "hash": str(hash(source))}

    def read(self, *items, **more):
        return core.text_of(reader.tool_read({"items": list(items), **more}))

    def test_functions(self):
        self.assertEqual(reader.functions(SCRIPT.split("\n")), [("small", 3, 3), ("deep", 4, 9), ("M.go", 10, 12), ("M.late", 13, 15)])

    def test_one_function_only(self):
        text = self.read("Shop.go")
        self.assertIn("== SSS.Shop:10-12\nfunction M.go", text)
        self.assertNotIn("local M", text)

    def test_shown_parts_are_skipped_until_changed(self):
        self.read("Shop:4-9")
        self.assertIn("already shown", self.read("Shop:5-8"))
        self.assertIn("return small()", self.read("Shop:5-8", again=True))
        self.assertIn("function M.go", self.read("Shop:5-12"))
        self.write("SSS.Shop", SCRIPT.replace("return 0", "return 9"))
        self.assertIn("return 9", self.read("Shop:4-9"))

    def test_only_new_lines_are_shown(self):
        self.read("Shop:4-9")
        text = self.read("Shop:1-15")
        self.assertNotIn("return small()", text)
        self.assertIn(":1-3\n", text)
        self.assertIn(":10-15\n", text)
        self.assertEqual(reader.fresh([[4, 9]], 1, 11), [[1, 3], [10, 11]])
        self.assertEqual(reader.fresh([[4, 5]], 1, 11), [[1, 11]])
        self.assertEqual(reader.fresh([[1, 20]], 3, 11), [])

    def test_topic_finds_the_function_with_the_rare_word(self):
        self.write("SSS.Coins", "local function pay(player)\n\treturn 1\nend\nlocal function lateFee(player)\n\treturn 2\nend")
        self.write("SSS.Skip", "local function lateFee() end")
        with mock.patch.object(reader, "config", lambda: {"ignore": ["Skip"]}):
            text = self.read("?player lateFee")
            self.assertTrue(text.startswith("== SSS.Coins:4-6"))
            self.assertNotIn("Skip", text)
            self.assertIn("nothing about unicorn", self.read("?unicorn"))

    def test_topic_keeps_words_used_in_a_few_scripts(self):
        for n in range(30):
            self.write(f"SSS.Other{n}", "return 1")
        for n in range(4):
            self.write(f"SSS.Use{n}", "local function f()\n\treturn stamina\nend")
        self.write("SSS.Dodge", "local function dodge()\n\treturn 1\nend")
        self.write("SSS.Settings", "return { STAMINA_DRAIN = 12 }")
        with mock.patch.object(reader, "config", dict):
            self.assertIn("STAMINA_DRAIN = 12", self.read("?stamina dodge"))

    def test_topic_names_what_did_not_fit(self):
        with mock.patch.object(reader, "config", dict):
            self.assertIn("also (", core.text_of(reader.tool_read({"items": ["?return"], "lines": 3})))

    def test_lines_with_text_name_their_function(self):
        self.assertIn("6 [deep] return small()", self.read("Shop~small()"))

    def test_mistakes_name_what_exists(self):
        self.assertIn("no script Nope", self.read("Nope"))
        self.assertIn("deep", self.read("Shop.deeep"))
        self.write("RS.Shop", SCRIPT)
        self.assertIn("could be: RS.Shop, SSS.Shop", self.read("Shop"))

    def test_one_bad_item_does_not_stop_the_rest(self):
        result = reader.tool_read({"items": ["Nope", "Shop2.go"]})
        self.assertFalse(result["isError"])
        self.assertIn("function M.go", core.text_of(result))


class Pictures(unittest.TestCase):
    def test_close_up_goes_where_the_pictures_differ(self):
        from PIL import Image

        first = Image.new("RGB", (120, 120), (90, 90, 90))
        second = first.copy()
        second.paste((255, 0, 0), (90, 10, 110, 30))
        (right, up), apart = jobs.most_different(first, second)
        self.assertGreater(right, 0.3)
        self.assertGreater(up, 0.3)
        self.assertGreater(apart, 0)

    def test_camera_looks_from_the_named_side(self):
        camera, target = jobs.aim([0, 5, 0], "front", 2)
        self.assertGreater(camera[2], 2)
        self.assertEqual([round(v, 6) for v in target], [0, 5, 0])
        near, _ = jobs.aim([0, 5, 0], "front", 2, 0.4)
        self.assertLess(near[2], camera[2])
        _, moved = jobs.aim([0, 5, 0], "front", 2, 1, (0.5, 0))
        self.assertGreater(moved[0], 0)

    def test_model_code_fills_in(self):
        sent = []
        with mock.patch.object(models.studio, "pick", lambda *_: "x"), mock.patch.object(models, "run_luau", lambda code, **_: (sent.append(code) or True, "ok", [])):
            models.tool_model({"action": "name", "target": "A", "groups": {"G1": {"name": "Bed"}}})
            models.tool_model({"action": "fit", "target": "A", "like": "B"})
            models.tool_model({"action": "place", "target": "A", "into": ["B"], "turn": 90})
            self.assertTrue(models.tool_model({"action": "fit", "target": "A", "like": "B", "mode": "odd"})["isError"])
        self.assertEqual(len(sent), 3)
        self.assertTrue(all("%.2f" in code and "%%" not in code for code in sent))


class Playing(unittest.TestCase):
    def setUp(self):
        self.studio = FakeStudio()
        self.lua, folder = [], tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        rules = {"attribute": "ServerStorage.TestSave", "prefix": "Test_", "stores": ["Data"], "keys": ["inv_{user}"]}

        def run(code, datamodel="Edit", studio_id=None, **_):
            self.lua.append(code)
            return True, "true" if "SetAttribute" in code else "0" if "RemoveAsync" in code else "1", []

        patches = [
            mock.patch.object(play, "studio", self.studio), mock.patch.object(extras, "studio", self.studio), mock.patch.object(server, "studio", self.studio),
            mock.patch.object(play, "still_stopping", self.studio.stopping), mock.patch.object(play, "run_luau", run), mock.patch.object(play, "config", lambda: {"test_save": rules}),
            mock.patch.object(play, "MARK", os.path.join(folder.name, "mark.json")), mock.patch.object(play.time, "sleep", lambda _: None),
            mock.patch.object(extras, "run_live", lambda code, *_: (True, "77")),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def attributes(self):
        return [code.split("SetAttribute(")[1].split(")")[0] for code in self.lua if "SetAttribute" in code]

    def test_start_waits_for_the_last_session_to_close(self):
        self.assertEqual(play.start(), "")
        self.assertEqual(play.stop(), "")
        self.assertEqual(play.start(), "")
        self.assertEqual(self.studio.mode, "Play")

    def test_stop_waits_too(self):
        play.start()
        play.stop()
        self.assertEqual(self.studio.left, 0)

    def test_session_cleans_up_after_a_crash(self):
        with self.assertRaises(ZeroDivisionError):
            with play.Session("Crash"):
                1 / 0
        self.assertEqual(self.studio.mode, "Edit")
        self.assertIsNone(play.marked())
        self.assertEqual(self.attributes()[-1], '"TestSave", nil')
        self.assertTrue(any("Test_Crash_Data" in code and "inv_77" in code for code in self.lua))

    def test_switch_is_off_while_playing(self):
        with play.Session("Now"):
            self.assertEqual(self.attributes(), ['"TestSave", "Test_Now"', '"TestSave", nil'])

    def test_rejoin_keeps_the_save(self):
        with play.Session("Twice") as game:
            game.rejoin()
            self.assertFalse(any("RemoveAsync" in code for code in self.lua))
        self.assertEqual(sum("RemoveAsync" in code for code in self.lua), 1)

    def test_a_killed_run_is_cleaned_up_later(self):
        play.mark("Test_Dead", [5])
        with play.Session():
            self.assertIsNone(play.marked())
        self.assertTrue(any("Test_Dead_Data" in code and "inv_5" in code for code in self.lua))

    def test_someone_elses_play_is_left_alone(self):
        self.studio.mode = "Play"
        with self.assertRaises(RuntimeError):
            play.Session("X").__enter__()
        self.assertTrue(server.tool_play({"start": True})["isError"])
        self.assertFalse(any(name == "start_stop_play" for name, _ in self.studio.log))

    def test_save_only_outside_play(self):
        self.assertFalse(server.tool_save({})["isError"])
        self.studio.mode = "Play"
        self.assertTrue(server.tool_save({})["isError"])
        self.assertEqual(sum(name == "save_place" for name, _ in self.studio.log), 1)


class Swap(unittest.TestCase):
    def test_places_are_listed_once_per_area(self):
        lines = ["Workspace.Map.Sign1.Decal\tTexture", "Workspace.Map.Sign2.Decal\tTexture", "Workspace.Map.Sign2.Decal\tTexture", "RS.Door\tMeshId 1.00,2.00,3.00"]
        self.assertEqual(jobs.grouped(lines), ["Workspace.Map.*.Decal Texture: Sign1, Sign2 x2", "RS.Door MeshId 1.00,2.00,3.00"])

    def test_swap_does_not_repeat_what_uses_listed_and_can_be_undone(self):
        edits, kept = [{"id": "1"}], []
        with mock.patch.object(jobs.studio, "pick", lambda *_: "x"), mock.patch.object(jobs.history, "record", lambda e, _: kept.append(e)):
            with mock.patch.object(jobs, "run_luau", lambda *_, **__: (True, "1 objects, 1 scripts\nWorkspace.A.B\tTexture\nSSS.S:3 x = 5", [])):
                self.assertIn("SSS.S:3", core.text_of(jobs.tool_uses({"id": "55555"})))
            with mock.patch.object(jobs, "run_luau", lambda *_, **__: (True, "1 objects, 1 scripts changed\nWorkspace.A.B\tTexture\nSSS.S x1", edits)):
                self.assertEqual(core.text_of(jobs.tool_swap({"old": "55555", "new": "66666"})), "1 objects, 1 scripts changed, the same places `uses` listed")
                self.assertIn("SSS.S x1", core.text_of(jobs.tool_swap({"old": "55555", "new": "66666"})))
        self.assertEqual(kept, [edits, edits])


class Checker(unittest.TestCase):
    def test_many_scripts_are_checked_in_one_run(self):
        runs = []

        def run(command, **_):
            runs.append(command)
            return mock.Mock(stdout="".join(f"{path}:2:1-3: (W0) TypeError: bad {n}\n" for n, path in enumerate(command[-2:])), stderr="")

        tree = json.dumps({"path": "A", "children": [{"path": "B"}]})
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(quality.subprocess, "run", run):
            found = quality.analyze(("lsp", "types"), tree, {"A": "x/A.luau", "B": "x/B.luau"}, {"A": "a", "B": "b"}, folder)
        self.assertEqual((len(runs), len(found["A"]), len(found["B"])), (1, 1, 1))


class Log(unittest.TestCase):
    def test_stopping_is_read_from_studios_log(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "log")
            for text, expected in (("nothing", False), ("StopPlaySoloStart (waypoint #0", True), ("StopPlaySoloStart (waypoint #0\nStopPlaySoloEnd (waypoint #4", False)):
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text)
                self.assertEqual(play.still_stopping(path), expected)


class Pieces(unittest.TestCase):
    TRIANGLES = {"t": [[[0, 0, 0], [2, 0, 0], [0, 4, 0]], [[0, 0, 0], [0, 4, 0], [0, 0, 6]]], "c": ["ff0000", "00ff00"]}

    def write(self, data):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "parts.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        return path

    def go(self, action, path, replies, **more):
        calls = []

        def fake(*args, **named):
            inspect.signature(core.run_luau).bind(*args, **named)  # a setting the real one does not know must fail here too
            calls.append(args[0])
            return True, replies.pop(0) if replies else "1", []

        with mock.patch.object(pieces, "run_luau", fake), mock.patch.object(pieces, "send_string", lambda *_: "REF"), \
                mock.patch.object(pieces, "config", lambda: {"group_id": 5}):
            return pieces.ACTIONS[action]({"file": path, **more}, "one"), calls

    def test_centres_and_measures(self):
        _, (piece,) = pieces.load(self.write({"A": self.TRIANGLES}))
        self.assertEqual((piece["m"], piece["size"]), ([1, 2, 3], [2, 4, 6]))
        self.assertEqual(piece["t"][0], [1, -1, -2, -3, 1, -2, -3, -1, 2, -3])

    def test_colours_must_match_triangles(self):
        with self.assertRaises(ValueError):
            pieces.load(self.write({"A": {"t": self.TRIANGLES["t"], "c": ["ff0000"]}}))

    def test_same_mesh_uploads_once(self):
        path = self.write({"A": self.TRIANGLES})
        result, calls = self.go("upload", path, ["Success 123456"])
        self.assertEqual((core.text_of(result), len(calls)), ("A 123456", 1))
        result, calls = self.go("upload", path, [])
        self.assertIn("already uploaded", core.text_of(result))
        self.assertEqual(calls, [])

    def test_failed_upload_is_not_remembered(self):
        path = self.write({"A": self.TRIANGLES})
        result, _ = self.go("upload", path, ["Unknown nil"])
        self.assertTrue(result["isError"])
        self.assertEqual(pieces.ids_of(path), {})

    def test_changed_mesh_cannot_be_swapped_in(self):
        path = self.write({"A": self.TRIANGLES})
        self.go("upload", path, ["Success 123456"])
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"A": {**self.TRIANGLES, "c": ["ff0000", "0000ff"]}}, handle)
        result, calls = self.go("swap", path, [], into=["workspace.X"])
        self.assertTrue(result["isError"])
        self.assertEqual(calls, [])

    def test_preview_is_cleaned_up_after_an_error(self):
        path = self.write({"A": self.TRIANGLES})
        with mock.patch.object(jobs, "compare_pairs", side_effect=RuntimeError("no picture")):
            calls = []
            with mock.patch.object(pieces, "run_luau", lambda code, *_, **__: (calls.append(code), (True, "1", []))[1]), mock.patch.object(pieces, "send_string", lambda *_: "REF"):
                with self.assertRaises(RuntimeError):
                    pieces.preview({"file": path, "target": "workspace.Old"}, "one")
        self.assertEqual(calls[-1], pieces.PREVIEW_END)


class StudioLiteSkill(unittest.TestCase):
    def test_every_tool_the_skill_names_exists(self):
        text = core.text_of(server.tool_skill({"name": "studio-lite"}))
        named = set(re.findall(r'"(?:name|tool)":"(\w+)"', text)) | set(re.findall(r"`(\w+) \{", text))
        self.assertTrue({"item", "model", "steps", "test"} <= named)
        self.assertEqual(named - set(server.HANDLERS), set())


class ItemTest(unittest.TestCase):
    def test_line_says_what_went_wrong(self):
        self.assertEqual(itemtest.words({"ok": False, "why": "too far"}, "chair", ["place"], []), "chair: NOT PLACED too far")
        self.assertEqual(itemtest.words({"ok": True, "box": [0, 0, 0, 1, 2, 3]}, "chair", ["place"], ["DID NOT BREAK"]), "chair: placed 1.00 x 2.00 x 3.00, DID NOT BREAK")

    def test_known_harmless_lines_are_hidden(self):
        self.assertEqual(itemtest.quiet_errors("2 new\n[save] test store\nreal problem", ["test store"]), ["real problem"])

    def test_needs_the_games_own_file(self):
        with mock.patch.object(itemtest, "config", lambda: {"item_test": os.path.join(tempfile.mkdtemp(), "none.luau")}):
            with self.assertRaises(RuntimeError):
                itemtest.hooks()


if __name__ == "__main__":
    unittest.main()
