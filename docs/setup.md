# Setup and settings

## Other MCP clients

Register `server.py` as a stdio MCP server:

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

Start a new session afterwards. Once it works you can turn off your client's own Roblox Studio MCP extension,
because Studio Lite starts `StudioMCP.exe` itself. Keep Studio's own MCP setting on.

## Troubleshooting

- **No Roblox Studio connected:** open Studio with a place loaded and check its MCP setting is on.
- **Several Studios are open:** close the extra one, or pass `studio_id`.
- **StudioMCP.exe not found:** install or update Roblox Studio, or set `STUDIO_MCP_EXE`.
- **Uploads ask for group_id or user_id:** add it to `~/.studio-lite/config.json`.
- **Screenshots are full size:** install Pillow (`pip install pillow`).
- **New tools don't show up:** start a new AI session.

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
- `typecheck`: the first script edit downloads [luau-lsp](https://github.com/JohnnyMorganz/luau-lsp) 1.71.0
  (about 6 MB, SHA-256 checked) into `~/.studio-lite/tools`. Set it to `false` to turn that off.
- `item_test`: Luau file for the `item` tool (default `~/.studio-lite/item_test.luau`). It runs on the server in Play and returns a table with
  `breaker` (tool that breaks things), `start(count, gap)` (build a floor for that many items, `gap` studs apart; returns `{x, y, z, mouseUp, ignore}`: floor middle,
  pixels the game's mouse aim sits above the screen middle, console patterns to leave out), `stand(x, z)`, `give(name, amount)`, `have(name)`, `place(name, x)` (returns the block, or nil and why),
  `hold(name)` (returns the tool), `clear()` and `key(name)` (hotbar key like `"One"`). `me` is the player, `mod(path)` the module the game uses.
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

## Repeat the measurement

Open a new Baseplate, then:

```powershell
python docs/bench_place.py
python docs/benchmark.py --rounds 30
```

Text counts as characters / 4, pictures as width x height / 750. The fixed cost of the tool lists is not counted.
`python docs/charts.py` rebuilds the charts.
