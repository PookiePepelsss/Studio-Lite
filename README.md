# Studio Lite

**Drive Roblox Studio from an AI agent with about half the tokens, and do a whole play test or model import in one call.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Windows](https://img.shields.io/badge/platform-Windows-0078d4)
![MCP server](https://img.shields.io/badge/MCP-server-6a4ce2)

Studio Lite is a small MCP server that sits in front of Roblox's own Studio MCP. It cuts the tokens
each call costs and adds what that MCP lacks: one-call play tests, undo, pre-publish checks, a
local copy of your scripts, a mesh optimizer, a model importer, and the
[Roblox Luau skills](https://github.com/PookiePepelsss/Roblox-Skills) built in.

## Quick start

1. **Get it:** `git clone https://github.com/PookiePepelsss/Studio-Lite`
2. **Register it** (Claude Code; other MCP clients under [Setup details](#setup-details)):

   ```powershell
   claude mcp add --scope user studio-lite -- python -I C:\path\to\Studio-Lite\server.py
   ```

3. **Open Roblox Studio** with its MCP setting on, start a new AI session, and ask it to work in Studio.

You need Windows, Roblox Studio and Python 3.10 or newer. Nothing else to install.

## Tools

- **Work in Studio:** `run` (Luau with built-in helpers), `play`, `console`, `shot`
- **Ask by topic:** `read` with `?playtime save` finds the code about those words in all scripts, best first, rare words count more. Lines already shown are left out
- **Read only what matters:** `read` takes several requests at once: `Shop.buy` (one function), `Shop:40-80`, `Shop~price` (lines with that text and the function they are in) or `Shop` (list of functions). Lines shown in the last 45 minutes are skipped if they did not change
- **New models, step by step:** `model` (through `call`) with `look` splits a pile of loose parts into objects and shows every part in its own test colour, `name` groups, names and colours them, `fit` scales them to the old ones, `place` swaps them into a block and its held tool, undoable
- **Old next to new:** `compare` with `pairs` shows both from the same side, plus a close-up where they differ most
- **Whole jobs in one line:** `compare` copies objects to an empty spot, takes a labelled picture sheet (any of 8 angles) and cleans up. `uses` lists every object and script line with an asset id and who made it. `swap` replaces an asset everywhere, undoable. `upload` takes models, sounds, images and animations. `test` can wait `until` a condition is true.
- **From a shell or script:** `python sl.py compare '{"items":["RS.Blocks.torch"]}' -o out.jpg`, or `from sl import *` for `lua(code)` and `tool(name, ...)`.
- **Play input and animations:** `press` takes short words (`click Buy` finds a button by its text, `click 900 450`, `hold W 1.5`), `shot` with `anim` and `times` shows an animation frame by frame in one picture
- **Safer Play:** nothing takes over a Play session you started, and Play is only started once Studio has really closed the last one (starting too early jams Studio)
- **Play tests on a throwaway save:** `test` with `save=Name` sends the game's saves to a test store and deletes it at the end, even after a crash. In a script: `with Session("Name") as game:` gives `server`, `client`, `click`, `shot` and `rejoin`
- **Save the place:** `call` with `save` does what Ctrl+S does, and never publishes
- **Shorter answers:** long decimals are rounded, returned tables print as lines
- **Debug inside the running game:** `run` with `live=true` uses the same modules as the game; `watch(path, fn)` logs every call with arguments, results, time and caller, without stopping the game
- **Profiler in one call:** `profile` lists the slowest functions of server and client
- **Small tool list:** 15 tools, about 1,700 tokens; rarer ones run through `call`, details through `schema`
- **Mac:** finds StudioMCP in `/Applications/RobloxStudio.app` (not tested on a Mac yet)
- **Better code:** every script edit is compared with the version before it, and the answer lists only the new problems: type errors, misspelled properties, unused variables, hidden `pcall` failures, old APIs, loops that never wait, work done every frame
- **Type checker included:** the first edit downloads [luau-lsp](https://github.com/JohnnyMorganz/luau-lsp) 1.71.0 (about 6 MB, SHA-256 checked) into `~/.studio-lite/tools`; `"typecheck": false` in `config.json` turns it off
- **Fewer calls:** `steps` (several tools in order in one call), `run` with `save_as` and `use` (keep helper code once, use it by name)
- **Test and stay safe:** `test` (a whole play test in one call), `check` (before publishing), `undo`, `changes`
- **See more per picture:** `shot` with `around` (one object from 3 sides) or `views` (up to 6 cameras in one picture)
- **Code:** `sync` (scripts mirrored to your PC), `search`, `push` (write edited copies back)
- **Models:** `import_model` (zip to block in one call), `optimize` (fewer triangles, same shape), `export` (to OBJ, finds and flips inside-out pieces), `upload` (GLB to asset id)
- **More:** `skill` (Roblox Luau skills), `call` and `schema` (any other Studio MCP tool)

## Token use

**Ten jobs, done both ways** (measured 2026-12-24 in a generated test place: 202 scripts, about 32,000 lines,
18 models). Tokens in and out per round, calls in brackets:

| Job | Roblox's Studio MCP | Studio Lite | Tokens |
|---|---|---|---|
| Find the code about 10 topics | 6,941 (52) | **2,244** (10) | -68% |
| Read 10 functions, later again | 4,498 (20) | **1,953** (2) | -57% |
| Read one script top to bottom | 1,359 (1) | **1,067** (1) | -21% |
| List the functions of 8 scripts | 491 (1) | **467** (1) | -5% |
| Change 6 scripts and undo it | 720 (12) | **346** (2) | -52% |
| Replace an image in 12 objects and 3 scripts | 352 (2) | **161** (2) | -54% |
| Compare 2 pairs of models up close | 13,314 (8) | **1,092** (1) | -92% |
| Look at 6 places on the map | 9,965 (6) | **733** (1) | -93% |
| Sort, name and size 58 loose parts | 7,293 (5) | **4,390** (3) | -40% |
| Play test with 3 pictures | 5,112 (8) | **486** (1) | -90% |
| **All 10 jobs** | 50,043 (115) | **12,939** (24) | **-74%** |

That is 51% less text and 87% less in pictures. The average of 5 rounds, each with other scripts, functions and
models. Both ways ended with the same result every time. An earlier run of 20 rounds, before the latest fixes, came to
1,001,001 against 268,215 tokens.

- **Kind to the Studio MCP:** it was given the right line numbers and ready-made scripts for free, which real use does not have.
- **Slower inside the tools:** 34 against 22 seconds per round. Studio Lite checks every edit with a type checker and
  takes more, smaller pictures. The time an AI needs between calls is not counted, and there are far fewer calls.
- **Not counted:** the fixed cost of the tool lists. Text counts as characters / 4, pictures as width x height / 750.

Repeat it: open a new Baseplate, then `python docs/bench_place.py` and `python docs/benchmark.py --rounds 5`.
For your own place there is `--topics` and `--pair`.

**A whole long session:**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tokens-dark.svg">
  <img alt="Bar chart of tokens per category in one long session, before and after: about 2.4 million tokens before and about 1.2 million after" src="docs/images/tokens-light.svg" width="760">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/per-item-dark.svg">
  <img alt="Two bar charts: tool descriptions 106,000 characters before vs 7,300 after; one screenshot about 1,650 tokens before vs about 450 after" src="docs/images/per-item-light.svg" width="760">
</picture>

Measured on one long real session (about 4,500 Studio calls): about 2.4 million tokens with Roblox's
Studio MCP, about 1.2 million with Studio Lite. Short tasks save about a third, long sessions about
half, and screenshot-heavy work the most.

Mistakes explain themselves, so fewer follow-up calls are needed: a wrong name lists the similar ones that
exist, a failed `edit` shows the closest text in the script, console errors come with the script lines they
point at, and every edit is searched for names that are declared nowhere. `shot` with `changed=true` returns
only the part of the picture that differs, and `stats` shows what each tool really cost.

Answers stay short by themselves: script hits are grouped by script, equal siblings in `tree` become one
line, a long answer is cut and saved whole under `~/.studio-lite/out/`, and running the same code again
with the same result only says so (`full=true` shows it).

## Speed

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/calls-dark.svg">
  <img alt="Bar chart of calls per job: model import about 15 steps before vs 1 call after; play test 5 to 8 calls vs 1; undo by hand vs 1 call" src="docs/images/calls-light.svg" width="760">
</picture>

Fewer calls means fewer round trips for the AI to wait on: a play test takes about 8 seconds in one
call, a model import about 15 seconds, and a search of all scripts about 0.3 seconds from the local
copy. Smaller results also mean less for the model to read each time.

## Safety and your data

- **What it can change:** only what you or your AI ask for. `run` executes the Luau it is given in
  your open Studio, the same as Roblox's Studio MCP. Nothing is published to Roblox; you publish
  your place yourself. `save` stores a new place version, so an AI should only use it when you ask.
- **Undo:** every `edit()` saves the script's previous text on your PC before writing, so `undo`
  can put it back even after Studio restarts. Edits made other ways (plain `Source =` writes,
  Roblox's own tools) are not covered.
- **Uploads:** `optimize` and `import_model` upload meshes and models to Roblox under the group or
  user in your config. Uploaded assets stay in that account's creations.
- **On your PC:** `~/.studio-lite/` holds your config, undo copies, the change log and the script
  mirror. Nothing is sent anywhere except Roblox, through Roblox's own `StudioMCP.exe`.
- **Checks are guides:** `check` and the mesh error limit catch common mistakes; read the results
  before publishing.

## Troubleshooting

- **No Roblox Studio connected:** open Studio with a place loaded and check its MCP setting is on.
- **Several Studios are open:** close the extra one, or pass `studio_id`.
- **StudioMCP.exe not found:** install or update Roblox Studio, or set `STUDIO_MCP_EXE`.
- **Uploads ask for group_id or user_id:** add it to `~/.studio-lite/config.json`.
- **Screenshots are full size:** install Pillow (`pip install pillow`).
- **New tools don't show up:** start a new AI session.

## Limitations

- Windows only, as built (it looks for `StudioMCP.exe` in the Windows Roblox folder).
- It depends on Roblox's `StudioMCP.exe`. If Roblox changes that program a lot, Studio Lite may need an update.
- Screenshots are shrunk to 800 px by default; pass `width: 0` or `crop` when detail matters.
- A Studio MCP tool not wrapped by Studio Lite needs one `schema` lookup before its first `call`.
- Token figures come from a generated test place and one long real session; your savings depend on how you work.

## Configuration

`~/.studio-lite/config.json` is created on first use:

```json
{
  "group_id": null,
  "user_id": null,
  "places": null,
  "gui_allowlist": null,
  "require_strict": true,
  "no_comments": false,
  "test_save": null,
  "ignore": []
}
```

- `group_id` or `user_id`: who owns meshes and models uploaded by `optimize` and `import_model`. Use the group that owns your game, or animations and meshes may not load for players.
- `places`: place ids to prefer when several Studios are open. Without it, the one place synced before is used.
- `gui_allowlist`: dotted path of a script listing allowed GUI names, checked by `check`.
- `require_strict`, `no_comments`: rules for `check`.
- `ignore`: scripts whose path contains one of these words are left out of topic reading (old copies, plugins).
- `test_save`: how your game is told to use a test store, for `test` with `save`. Your game reads the attribute when Play starts and, only in Studio, opens stores named `<value>_<store>` instead of the real ones:

  ```json
  "test_save": {
    "attribute": "ServerStorage.TestSave",
    "prefix": "Test_",
    "stores": ["PlayerData"],
    "keys": ["player_{user}"]
  }
  ```

Undo copies, the change log and the script mirror live under `~/.studio-lite/` too.

## Bundled skills

`skills/` holds the 10 skills from [Roblox-Skills](https://github.com/PookiePepelsss/Roblox-Skills)
(the commit is in `skills/SOURCE.txt`): programming, reviewer, testing, economy, networking,
profiler, migration, crossserver, animation and vfx, each with its `SKILL.md`, `references/` and, where the repo has
them, `assets/`, `scripts/` and `evals/`. To update, copy the repo's inner skill folders over these.

## Setup details

**Requirements**

- Windows with Roblox Studio and its MCP setting turned on (Studio Lite finds the newest
  `StudioMCP.exe` under `%LOCALAPPDATA%\Roblox\Versions`, or set `STUDIO_MCP_EXE`).
- Python 3.10 or newer, standard library only. [Pillow](https://pypi.org/project/pillow/) is
  optional and only used to shrink and crop screenshots.

**Registering**

Clone the repo, then register `server.py` as a stdio MCP server in your client.

Claude Code:

```powershell
claude mcp add --scope user studio-lite -- python -I C:\path\to\Studio-Lite\server.py
```

Or add it to the client's MCP config by hand:

```json
{
  "mcpServers": {
    "studio-lite": {
      "type": "stdio",
      "command": "python",
      "args": ["-I", "C:\\path\\to\\Studio-Lite\\server.py"]
    }
  }
}
```

Start a new session after registering. Once it works, you can turn off your client's own Roblox
Studio MCP extension: Studio Lite starts `StudioMCP.exe` itself, and the 47 tool names no longer
take room in every session. Keep Studio's own MCP setting on.

## Files

- `server.py`, `core.py`, `history.py`, `features.py`, `extras.py`, `jobs.py`, `models.py`, `names.py`, `glb.py`, `play.py`, `reader.py`, `quality.py`, `typecheck.py`: the server. `sl.py`: the same tools from a shell or script.
- `prelude.luau`, `check.luau`, `qem.luau`: Luau that runs inside Studio.
- `skills/`: the bundled Roblox Luau skills.
- `tests/`: `python -m unittest discover tests`, no Studio needed.
- `docs/benchmark.py`, `docs/bench_jobs.py`, `docs/bench_place.py`: the ten-job test above, for a baseplate or your own place.
- `docs/charts.py`: rebuilds the charts in `docs/images/`.

## License

MIT, see `LICENSE`.
