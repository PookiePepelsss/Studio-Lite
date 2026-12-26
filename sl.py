"""studio-lite from a shell. `python sl.py run "return 1"`, `python sl.py read "?save playtime" Script.fn`, `python sl.py compare '{"items":["workspace.A"]}'`, or `python sl.py < code.luau`.
In a script: `from sl import *` gives lua(code, side), tool(name, **arguments), save(result, file), Session (play tests) and the modules."""

import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("STUDIO_LITE_QUIET", "1")

import core  # noqa: E402

core.utf8(sys.stdin, sys.stdout, sys.stderr)

import extras  # noqa: E402
import features  # noqa: E402
import server  # noqa: E402
from play import Session  # noqa: E402,F401


def lua(code, side=None, **options):
    """What the code returned, exactly: nothing folded, rounded or renumbered."""
    options.setdefault("exact", True)
    ok, text, _ = core.run_luau(code, datamodel=side, **options) if side else core.run_luau(code, **options)
    if not ok:
        raise RuntimeError(text)
    return text.strip()


def tool(name, /, **arguments):
    return server.HANDLERS[name](arguments)


def save(result, file=None):
    """Prints a tool result; writes its picture to file."""
    for part in result["content"]:
        if part["type"] == "text":
            print(part["text"])
        elif file:
            with open(file, "wb") as handle:
                handle.write(base64.b64decode(part["data"]))
    return not result.get("isError")


if __name__ == "__main__":
    words = sys.argv[1:]
    picture = words.pop(words.index("-o") + 1) if "-o" in words else None
    words = [w for w in words if w != "-o"]
    name = words[0] if words else "run"
    if name == "read" and len(words) > 1 and not words[1].startswith("{"):
        words = [name, json.dumps({"items": words[1:]})]
    given = words[1] if len(words) > 1 else "{}" if name != "run" else sys.stdin.read()
    if name not in server.HANDLERS:
        sys.exit(f"unknown tool {name}; there are: {', '.join(sorted(server.HANDLERS))}")
    arguments = {"code": given} if name == "run" and not given.lstrip().startswith("{\"") else json.loads(given)
    sys.exit(0 if save(server.HANDLERS[name](arguments), picture) else 1)
