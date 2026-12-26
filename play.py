"""Starts and stops Play without jamming Studio, and runs play tests on a throwaway save that is always cleaned up."""

import glob
import json
import os
import re
import time

import extras
from core import DATA, config, run_luau, studio, text_of

MARK = os.path.join(DATA, "test_save.json")
JAMMED = "hasn't finished yet"
STOP_LIMIT = 120


def mode(studio_id=None):
    """Edit, Play, ... as Studio reports it."""
    found = re.search(r"Studio Mode:\s*(\w+)", text_of(studio.call("get_studio_state", {}, studio_id)))
    return found.group(1) if found else "?"


def studio_log():
    folder = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "logs")
    found = glob.glob(os.path.join(folder, "*Studio*_last.log"))
    return max(found, key=os.path.getmtime) if found else None


def still_stopping(path=None, tail=3_000_000):
    """True while Studio is closing a play session. It already says Edit then, but starting Play jams it."""
    path = path or studio_log()
    if not path:
        return False
    try:
        with open(path, "rb") as handle:
            handle.seek(max(0, os.path.getsize(path) - tail))
            text = handle.read()
    except OSError:
        return False
    return text.rfind(b"StopPlaySoloStart (waypoint") > text.rfind(b"StopPlaySoloEnd (waypoint")


def wait_stopped(studio_id=None, limit=STOP_LIMIT):
    deadline = time.time() + limit
    while time.time() < deadline:
        if mode(studio_id) == "Edit" and not still_stopping():
            return True
        time.sleep(0.5)
    return False


def player_in(studio_id=None):
    ok, text, _ = run_luau("return #game:GetService('Players'):GetPlayers()", datamodel="Server", studio_id=studio_id, helpers=False)
    return ok and text.strip().isdigit() and int(text.strip()) > 0


def wait_player(studio_id=None, limit=45):
    deadline = time.time() + limit
    while time.time() < deadline:
        if player_in(studio_id):
            return True
        time.sleep(1)
    return False


def start(studio_id=None, ready_timeout=45):
    """Starts Play and waits for the player. Returns "" or what went wrong."""
    if not wait_stopped(studio_id):
        return "the last play session is still closing"
    result = studio.call("start_stop_play", {"is_start": True}, studio_id)
    said = text_of(result)
    if result.get("isError") and JAMMED in said:
        run_luau("task.spawn(function() pcall(function() game:GetService('StudioTestService'):ExecutePlayModeAsync({}) end) end) return 1", studio_id=studio_id, helpers=False)
    elif result.get("isError"):
        return "could not start Play: " + said[:300]
    return "" if wait_player(studio_id, ready_timeout) else "Play started, but no player joined within the timeout"


def stop(studio_id=None):
    """Stops Play, waits until Studio really closed it, and removes a test save. Returns "" or what went wrong."""
    result = studio.call("start_stop_play", {"is_start": False}, studio_id)
    said = text_of(result)
    if result.get("isError") and mode(studio_id) != "Edit":
        run_luau("game:GetService('StudioTestService'):EndTest('done') return 1", datamodel="Server", studio_id=studio_id, helpers=False)
    if not wait_stopped(studio_id):
        return "Play did not stop: " + said[:200]
    return clean_up(studio_id)


# Throwaway saves -----------------------------------------------------------------------------


def save_rules():
    rules = config().get("test_save")
    if not rules:
        raise RuntimeError('test saves need "test_save" in ~/.studio-lite/config.json: {"attribute": "ServerStorage.Name", "prefix": "Test_", "stores": ["PlayerData"], "keys": ["player_{user}"]}')
    return rules


def flip(value, studio_id=None):
    """Sets the attribute that sends the game's saves to a test store; None switches it off."""
    where, name = save_rules()["attribute"].rsplit(".", 1)
    wanted = "nil" if value is None else json.dumps(value)
    ok, text, _ = run_luau(f"local at = path({json.dumps(where)}) at:SetAttribute({json.dumps(name)}, {wanted}) return at:GetAttribute({json.dumps(name)}) == {wanted}", studio_id=studio_id, exact=True)
    if not ok or text.strip() != "true":
        raise RuntimeError("could not switch the test save: " + text[:200])


def store_name(label):
    name = save_rules()["prefix"] + re.sub(r"\W", "", label)
    if len(name) > 37:
        raise RuntimeError("test save name is too long")
    return name


def mark(name, users=()):
    os.makedirs(DATA, exist_ok=True)
    with open(MARK, "w", encoding="utf-8") as handle:
        json.dump({"name": name, "users": sorted(set(users))}, handle)


def marked():
    try:
        with open(MARK, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def clean_up(studio_id=None):
    """Switches the test save off and deletes what it stored; also finishes the job for a run that was killed."""
    left = marked()
    if not left:
        return ""
    rules = save_rules()
    flip(None, studio_id)
    keys = [key.format(user=user) for user in left["users"] for key in rules["keys"]]
    stores = [f"{left['name']}_{store}" for store in rules["stores"]]
    if keys:
        code = (
            "local bad = 0 local D = game:GetService('DataStoreService') "
            f"for _, s in HttpService:JSONDecode({json.dumps(json.dumps(stores))}) do for _, k in HttpService:JSONDecode({json.dumps(json.dumps(keys))}) do "
            "if not pcall(function() D:GetDataStore(s):RemoveAsync(k) end) then bad += 1 end end end return bad"
        )
        ok, text, _ = run_luau(code, studio_id=studio_id, exact=True)
        if not ok or text.strip() != "0":
            return f"test save {left['name']} could not be deleted completely: {text[:200]}"
    os.remove(MARK)
    return ""


class Session:
    """A play test that always ends well: `with Session("Name") as game: game.server("return 1")`.
    With a name the game saves to a throwaway store. rejoin() closes Play and joins again on the same save."""

    def __init__(self, save=None, studio_id=None, wait=3, ready_timeout=45, keep=False):
        self.studio_id = studio.pick(studio_id)
        self.save = store_name(save) if save else None
        self.wait, self.ready_timeout, self.keep = wait, ready_timeout, keep
        self.pictures = []

    def __enter__(self):
        now = mode(self.studio_id)
        if now == "?":
            raise RuntimeError(f"Studio {self.studio_id} is not connected; it gets a new id when the place is reopened (list_roblox_studios)")
        if now != "Edit":
            raise RuntimeError("Play is already running, maybe the user is testing")
        if not wait_stopped(self.studio_id):
            raise RuntimeError("the last play session is still closing")
        problem = clean_up(self.studio_id)
        if problem:
            raise RuntimeError(problem)
        self.begin()
        return self

    def begin(self):
        if self.save:
            mark(self.save, (marked() or {}).get("users", []))
            flip(self.save, self.studio_id)
        try:
            problem = start(self.studio_id, self.ready_timeout)
        finally:
            if self.save:
                flip(None, self.studio_id)
        if self.save and not problem:
            try:
                users = self.server("local o = {} for _, p in Players:GetPlayers() do o[#o + 1] = p.UserId end return table.concat(o, ',')")
                mark(self.save, [*marked()["users"], *(int(user) for user in users.split(",") if user)])
            except Exception as error:  # Play would stay open: `with` only closes what it entered
                problem = f"could not read who joined: {error}"
        if problem:
            self.end()
            raise RuntimeError(problem)
        time.sleep(self.wait)

    def end(self):
        return stop(self.studio_id)

    def __exit__(self, *_):
        if not self.keep:
            problem = self.end()
            if problem:
                print("[studio-lite] " + problem)

    def rejoin(self):
        """Leaves and joins again; the save made so far stays."""
        result = studio.call("start_stop_play", {"is_start": False}, self.studio_id)
        if not wait_stopped(self.studio_id):
            raise RuntimeError("Play did not stop: " + text_of(result)[:200])
        self.begin()

    def live(self, side, code, timeout=30):
        ok, text = extras.run_live(code, side, self.studio_id, timeout)
        if not ok:
            raise RuntimeError(text)
        return text.strip()

    def server(self, code, timeout=30):
        return self.live("Server", code, timeout)

    def client(self, code, timeout=30):
        return self.live("Client", code, timeout)

    def press(self, *steps):
        result = extras.tool_press({"do": list(steps), "studio_id": self.studio_id})
        if result.get("isError"):
            raise RuntimeError(text_of(result))

    def click(self, what):
        self.press(f"click {what}", "wait 0.6")

    def shot(self, camera=None, target=None):
        """Takes a picture of the player's screen and keeps it for sheet()."""
        self.pictures.append(extras.picture(self.studio_id, "Client", camera, target))
        return self.pictures[-1]

    def sheet(self, file, width=700):
        extras.sheet(self.pictures, width, False).convert("RGB").save(file)
        return file
