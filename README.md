# Studio Lite

A small MCP server that lets an AI agent drive Roblox Studio with far fewer tokens than Roblox's
own Studio MCP, and do more per call: one-call play tests, undo, pre-publish checks, a local
script mirror, a mesh optimizer, a model importer, and the
[Roblox Luau skills](https://github.com/PookiePepelsss/Roblox-Skills) built in.

It starts its own copy of Roblox's `StudioMCP.exe` (shipped with Roblox Studio) and talks to it
over stdio. If Studio restarts, reconnects under a new id or `StudioMCP.exe` stops, Studio Lite
finds it again by itself.

## Tools

- **Work in Studio:** `run` (Luau with built-in helpers), `play`, `console`, `shot`
- **Test and stay safe:** `test` (a whole play test in one call), `check` (before publishing), `undo`, `changes`
- **Code:** `sync` (scripts mirrored to your PC), `search`
- **Models:** `import_model` (zip to block in one call), `optimize` (fewer triangles, same shape)
- **More:** `skill` (Roblox Luau skills), `call` and `schema` (any other Studio MCP tool)

<details>
<summary>What each tool does</summary>

| Tool | What it does |
|---|---|
| `run` | Runs Luau in Studio with a helper library (below). Every returned value is shown, output is capped at 6,000 characters (`max_chars`), runs of identical lines are folded, and error line numbers point at your own code. |
| `play` | Starts or stops Play mode. |
| `console` | Only the Studio output that is new since the last read (`all` for the whole log), repeats collapsed, stack-trace filler dropped. `filter`, `errors_only`. |
| `shot` | A viewport screenshot, shrunk to 800 px (about 450 image tokens instead of about 1,650; `width: 0` for full size). `crop: [x0, y0, x1, y1]` (fractions) for a cheap close-up. |
| `test` | A whole play test in one call: start Play, wait for the player, run `server` and `client` Luau, wait, report the new console lines, stop Play. |
| `check` | Pre-publish check of the scripts edited this session (or `paths`, or a `root`): compiles, `--!strict`, deprecated APIs, comment lines, and GUI names against your GUI allow list. |
| `changes` | Every script changed with `edit()`, newest last. |
| `undo` | Restores the script from before the last edit (`steps`, or `id` from `changes`). The previous text of every edit is saved on your PC, so undo works even after Studio restarts. Refuses when later edits to the same script would be lost, unless `force`. |
| `sync` | Mirrors the game's own scripts to `~/.studio-lite/sync/<place>`; after the first run only changed scripts are fetched. |
| `search` | Searches that mirror on your PC (plain text or `regex`, `within` a path), syncing changed scripts first. |
| `optimize` | Reduces a MeshPart's triangles while keeping its shape (quadric edge collapse, max surface shift `max_error`, default 0.15% of its size), uploads the new mesh and applies it to every part using the same mesh. `dry_run` reports the result without changing anything. |
| `import_model` | Turns an OBJ + MTL zip or folder into a block's new look: one part per material with the exact MTL colours, uploaded, fitted to the block's old visible size, old visible meshes replaced, shadows off on small parts, the largest part solid (or `solid`), `yaw` to turn it, `copy` for a Workspace copy. |
| `skill` | The bundled Roblox Luau skills, loaded on demand. |
| `call` | Any other Studio MCP tool by name (asset inserts, keyboard and mouse input...). `studio_id` is filled in. |
| `schema` | The arguments of one Studio MCP tool, for `call`. |

</details>

<details>
<summary>Helpers inside <code>run</code></summary>

| Helper | Returns |
|---|---|
| `path("ServerScriptService.X.Y")` | The instance. Names containing dots work (`...Root.0`). |
| `src(script)` | Source text. |
| `lines(script, first, last)` | Numbered lines (default 80). |
| `grep(text, {lua = bool, root = path, limit = 60, width = 140})` | `path:line text` across the game's own scripts (skips `rbxts_include`, TopbarPlus and Cmdr). |
| `edit(script, {{old, new[, count]}, ...})` | Exact replacements, each checked to match `count` times (default 1), compile-checked, then written with `UpdateSourceAsync` and saved for `undo`. Nothing is written if any check fails. |
| `bounds(model[, relativeToPart])` | Visible size, min and max. |
| `tree(instance, depth = 2, limit = 200)` | Compact child listing with sizes and values. |
| `count(instance, className)` | Number of descendants (of a class). |
| `hash(text)` | A short fingerprint of a string. |
| `j(value)` | JSON text. |

Script and instance arguments accept either the instance or a dotted path.

</details>

## Token use

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tokens-dark.svg">
  <img alt="Bar chart of tokens per category in one long session, before and after: about 2.4 million tokens before and about 1.2 million after" src="docs/images/tokens-light.svg" width="760">
</picture>

Measured on one long real working session with Roblox's Studio MCP: about 4,500 Studio calls and
roughly 2.4 million tokens of Studio traffic. The same work through Studio Lite, estimated per item
(tokens are approximate, about 4 characters each):

| Where the tokens go | Before (Studio MCP) | After (Studio Lite) | Saved |
|---|---|---|---|
| Screenshots (477) | ~790,000 | ~215,000 | ~575,000 |
| Luau code sent (2,728 scripts) | ~670,000 | ~500,000-570,000 | ~100,000-170,000 |
| Script reads and console output | ~250,000 | ~130,000 | ~120,000 |
| Play tests (~100, 5-8 calls each before) | ~300,000 | ~50,000-150,000 | ~150,000-250,000 |
| Model imports and mesh optimizing | ~200,000 | ~50,000-100,000 | ~100,000-150,000 |
| Code searches | ~80,000 | ~30,000 | ~50,000 |
| Other Studio results | ~110,000 | ~110,000 | none |
| **Session total** | **~2,400,000** | **~1,100,000-1,300,000** | **~45-50%** |

On top of that, every session saves about 25,000 tokens of tool descriptions once your client's own
Roblox Studio MCP is turned off (47 tools, about 106,000 characters, against 15 tools and about
7,300 characters).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/per-item-dark.svg">
  <img alt="Two bar charts: tool descriptions 106,000 characters before vs 7,300 after; one screenshot about 1,650 tokens before vs about 450 after" src="docs/images/per-item-light.svg" width="760">
</picture>

What to expect by kind of session:

| Session | Saving |
|---|---|
| A short task (a few edits and a play test) | about a third |
| A long build or debugging session | about half |
| Screenshot-heavy model and visual work | the most: each screenshot costs about a quarter |

## Speed

Most of an AI session's time goes into round trips: the model reads a result, thinks, and sends
the next call. Studio Lite makes a session faster mainly by needing fewer of them, and by sending
back less for the model to read each time. The Luau itself runs at the same speed in Studio.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/calls-dark.svg">
  <img alt="Bar chart of calls per job: model import about 15 steps before vs 1 call after; play test 5 to 8 calls vs 1; undo by hand vs 1 call" src="docs/images/calls-light.svg" width="760">
</picture>

| Job | Before (Studio MCP) | After (Studio Lite) |
|---|---|---|
| A play test (start, wait, check server and client, read console, stop) | 5-8 calls, each a model turn | 1 call, about 8 seconds |
| Importing a model zip as a block | about 15 steps over several minutes | 1 call, about 15 seconds |
| Searching all scripts | a Studio round trip every search | about 0.3 seconds from the local mirror (first sync about 14 seconds) |
| Optimizing a mesh | pasting about 8 KB of code, then checking | 1 call |
| Undoing a bad edit | rewriting the script by hand | 1 call |
| Each ordinary call | full-size results | smaller results, so the model reads and answers sooner |

The cost is small: about a millisecond of extra work per call to pass messages through, and the
first call of a session starts `StudioMCP.exe` (about a second).

## Configuration

`~/.studio-lite/config.json` is created on first use:

```json
{
  "group_id": null,
  "user_id": null,
  "gui_allowlist": null,
  "require_strict": true,
  "no_comments": false
}
```

- `group_id` or `user_id`: who owns meshes and models uploaded by `optimize` and `import_model`. Use the group that owns your game, or animations and meshes may not load for players.
- `gui_allowlist`: dotted path of a script listing allowed GUI names, checked by `check`.
- `require_strict`, `no_comments`: rules for `check`.

Undo copies, the change log and the script mirror live under `~/.studio-lite/` too.

## Bundled skills

`skills/` holds the 8 skills from [Roblox-Skills](https://github.com/PookiePepelsss/Roblox-Skills)
(the commit is in `skills/SOURCE.txt`): programming, reviewer, testing, economy, networking,
profiler, migration and crossserver, each with its `SKILL.md`, `references/` and, where the repo has
them, `assets/`, `scripts/` and `evals/`. To update, copy the repo's inner skill folders over these.

## Requirements

- Windows with Roblox Studio and its MCP setting turned on (Studio Lite finds the newest
  `StudioMCP.exe` under `%LOCALAPPDATA%\Roblox\Versions`, or set `STUDIO_MCP_EXE`).
- Python 3.10 or newer, standard library only. [Pillow](https://pypi.org/project/pillow/) is
  optional and only used to shrink and crop screenshots.

## Setup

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

| File | Purpose |
|---|---|
| `server.py` | MCP server: tool list and dispatch. |
| `core.py` | The `StudioMCP.exe` client (with reconnects) and running Luau. |
| `history.py` | Change log and undo. |
| `features.py` | Console, screenshots, play tests, checks, sync and search, optimizer, importer. |
| `glb.py` | OBJ + MTL to GLB conversion. |
| `prelude.luau`, `check.luau`, `qem.luau` | Luau run inside Studio: helpers, the pre-publish check, the mesh simplifier. |
| `skills/` | The bundled Roblox Luau skills. |
| `docs/charts.py` | Rebuilds the README charts in `docs/images/` (`python docs/charts.py`). |

## License

MIT, see `LICENSE`.
