# Studio Lite

A small MCP server that lets an AI agent drive Roblox Studio with far fewer tokens than Roblox's
own Studio MCP, with the [Roblox Luau skills](https://github.com/PookiePepelsss/Roblox-Skills)
built in.

It starts its own copy of Roblox's `StudioMCP.exe` and talks to it over stdio, then offers seven
compact tools instead of Studio MCP's 47:

| Tool | What it does |
|---|---|
| `run` | Runs Luau in Studio with a helper library added in front (below). Output is capped at 6,000 characters unless `max_chars` says otherwise, and runs of identical lines are folded into one with a count. Error line numbers point at your own code. |
| `play` | Starts or stops Play mode. |
| `console` | Only the Studio output that is new since the last read (`all: true` for the whole log), with repeated lines collapsed (`xN`) and stack-trace filler dropped. Optional filter and `errors_only`. |
| `shot` | A viewport screenshot from a camera position, looking at a target, shrunk to 800 px wide by default (about 450 image tokens instead of about 1,650; `width: 0` for full size). `crop: [x0, y0, x1, y1]` (fractions 0-1) keeps only that area, a sharper close-up for even fewer tokens. |
| `skill` | The bundled Roblox Luau skills, loaded on demand: no arguments lists them, `name` returns a skill's `SKILL.md`, `name` + `file` returns one of its references, templates or scripts. |
| `call` | Any other Studio MCP tool by name (asset uploads and inserts, keyboard and mouse input...). `studio_id` is filled in. |
| `schema` | The arguments of one Studio MCP tool, for `call`. |

When only one Studio is open, its id is found and remembered automatically.

## Why it uses fewer tokens

Measured on one long working session (about 4,500 Studio calls, roughly 2.4 million tokens of
Studio traffic), Studio Lite would have used about 35-40% fewer tokens:

| | Studio MCP | Studio Lite |
|---|---|---|
| Tool descriptions | about 106,000 characters (47 tools) | about 4,100 (7 tools) |
| Screenshots | about 1,650 tokens each | about 450 each |
| Repeated helper code in scripts | retyped every call | built in |
| Big reads | full text | capped line ranges, repeated lines folded |
| Console | whole log every time | only new lines, repeats collapsed, stack filler dropped |

## Helpers available inside `run`

| Helper | Returns |
|---|---|
| `path("ServerScriptService.X.Y")` | The instance. Names containing dots work (`...Root.0`). |
| `src(script)` | Source text (and the script). |
| `lines(script, first, last)` | Numbered lines (default 80). |
| `grep(text, {lua = bool, root = path, limit = 60, width = 140})` | `path:line text` across the game's own scripts (skips `rbxts_include`, TopbarPlus and Cmdr). Plain text unless `lua = true`. |
| `edit(script, {{old, new[, count]}, ...})` | Exact replacements, each checked to match `count` times (default 1), compile-checked, then written with `UpdateSourceAsync`. Nothing is written if any check fails. |
| `bounds(model[, relativeToPart])` | Visible size, min and max. |
| `tree(instance, depth = 2, limit = 200)` | Compact child listing with sizes and values. |
| `count(instance, className)` | Number of descendants (of a class). |
| `j(value)` | JSON text. |

Any argument that takes a script or instance accepts either the instance or a dotted path.

## Bundled skills

`skills/` holds the 8 skills from [Roblox-Skills](https://github.com/PookiePepelsss/Roblox-Skills)
(the commit is in `skills/SOURCE.txt`): programming, reviewer, testing, economy, networking,
profiler, migration and crossserver. Each has its `SKILL.md`, `references/`, and where the repo has
them, `assets/`, `scripts/` and `evals/`. To update, copy the repo's inner skill folders over these.

## Requirements

- Windows with Roblox Studio installed and the Studio MCP enabled (Studio ships `StudioMCP.exe`
  under `%LOCALAPPDATA%\Roblox\Versions`; Studio Lite finds the newest one, or set `STUDIO_MCP_EXE`).
- Python 3.10 or newer. Nothing else is required; [Pillow](https://pypi.org/project/pillow/)
  is optional and only used to shrink screenshots (without it they are passed through full size).

## Setup

Tip: when Studio Lite is set up, turning off Roblox's own Studio MCP in your client saves a little more, since its 47 tool names and instructions are no longer listed in every session. Keep it if you use a tool Studio Lite only reaches through `call`.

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

Start a new session after registering. Roblox's own Studio MCP keeps working alongside it.

## Files

| File | Purpose |
|---|---|
| `server.py` | The MCP server and the client for `StudioMCP.exe`. Plain Python standard library. |
| `prelude.luau` | The helper library added in front of every `run`. |
| `skills/` | The bundled Roblox Luau skills. |

## License

MIT, see `LICENSE`.
