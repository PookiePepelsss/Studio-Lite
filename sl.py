"""studio-lite from a shell. `python sl.py run "return 1"`, `python sl.py compare '{"items":["workspace.A"]}'`, or `python sl.py < code.luau`.
In a script: `from sl import *` gives lua(code, side), tool(name, **arguments), save(result, file) and the modules."""

import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("STUDIO_LITE_QUIET", "1")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import core  # noqa: E402
import extras  # noqa: E402
import features  # noqa: E402
import server  # noqa: E402


def lua(code, side=None, **options):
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
            open(file, "wb").write(base64.b64decode(part["data"]))
    return not result.get("isError")


if __name__ == "__main__":
    words = sys.argv[1:]
    picture = words.pop(words.index("-o") + 1) if "-o" in words else None
    words = [w for w in words if w != "-o"]
    name = words[0] if words else "run"
    given = words[1] if len(words) > 1 else "{}" if name != "run" else sys.stdin.read()
    arguments = {"code": given} if name == "run" and not given.lstrip().startswith("{\"") else json.loads(given)
    sys.exit(0 if save(server.HANDLERS[name](arguments), picture) else 1)
