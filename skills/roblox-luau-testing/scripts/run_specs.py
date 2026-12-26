#!/usr/bin/env python3
"""Run Luau specs against real, unmodified server modules without Roblox Studio.

Usage: python3 run_specs.py SPEC_OR_FOLDER [...] --src FOLDER [FOLDER ...] [--luau PATH]

Every module under --src and the TestKit harness are copied flat into a temp folder.
require(script.Parent.X), require(ReplicatedStorage.Shared.X) and WaitForChild("X") all become
require("./X"), and MockRoblox stands in for game, task, Instance, Enum, os, and warn.
Specs are *.spec.luau files that end with: if TestKit.run().failed > 0 then error("failed") end
Exit code 1 when any spec fails.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent / "assets"
NAMES = ["game", "workspace", "task", "Instance", "Enum", "os", "typeof", "warn", "RaycastParams", "OverlapParams", "Vector3", "CFrame"]
PRELUDE = "local MockRoblox = require(\"./MockRoblox\") local {} = {} ".format(
    ", ".join(NAMES), ", ".join(f"MockRoblox.{name}" for name in NAMES))
# The module name is the last part of the path: .Name, ["Name"], or :WaitForChild("Name").
REQUIRE = re.compile(r"require\(\s*(?:[\w.\[\]:()\"' ]*?)(?:\.|\[\s*[\"']|\(\s*[\"'])(\w+)(?:[\"']\s*[\])])?\s*\)")


def prepare(source: str, mocked: bool) -> str:
    source = REQUIRE.sub(r'require("./\1")', source)
    if not mocked:
        return source
    lines = source.split("\n")
    # Reuse the directive line, so line numbers in errors still match the original file.
    if lines[0].startswith("--!"):
        lines[0] = PRELUDE
    else:
        lines[0] = PRELUDE + lines[0]
    return "\n".join(lines)


def collect(folders):
    modules = {}
    for folder in folders:
        for path in sorted(Path(folder).rglob("*.lua*")):
            if path.name.endswith((".spec.luau", ".server.luau", ".client.luau", ".spec.lua", ".server.lua", ".client.lua")):
                continue
            if (HARNESS / path.name).exists():
                continue  # the project carries its own copy of the test tools; ours are used
            if path.stem in modules and modules[path.stem].read_bytes() != path.read_bytes():
                sys.exit(f"two different modules are both named {path.stem}: {modules[path.stem]} and {path}")
            modules[path.stem] = path
    return modules


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("specs", nargs="+")
    parser.add_argument("--src", nargs="+", default=[])
    parser.add_argument("--luau", default=shutil.which("luau"))
    options = parser.parse_args()
    if not options.luau:
        sys.exit("luau not found. Download it from github.com/luau-lang/luau/releases, or pass --luau PATH")

    specs = []
    for name in options.specs:
        path = Path(name)
        specs += sorted(path.rglob("*.spec.luau")) if path.is_dir() else [path]
    if not specs:
        sys.exit("no *.spec.luau files found")
    modules = collect(options.src)

    failed = []
    for spec in specs:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            for path in HARNESS.glob("*.luau"):
                (work / path.name).write_text(prepare(path.read_text(encoding="utf-8"), False), encoding="utf-8")
            for name, path in modules.items():
                (work / f"{name}.luau").write_text(prepare(path.read_text(encoding="utf-8"), True), encoding="utf-8")
            (work / spec.name).write_text(prepare(spec.read_text(encoding="utf-8"), False), encoding="utf-8")
            print(f"== {spec}", flush=True)
            if subprocess.run([options.luau, spec.name], cwd=work, timeout=120).returncode != 0:
                failed.append(str(spec))
    print(f"{len(specs)} spec files run, {len(failed)} failed")
    for name in failed:
        print(f"  FAILED {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
