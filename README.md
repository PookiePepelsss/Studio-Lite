# Studio Lite

**Let an AI agent work in Roblox Studio with far fewer tokens and calls.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Windows](https://img.shields.io/badge/platform-Windows-0078d4)

Studio Lite is a small MCP server that sits in front of Roblox's own Studio MCP. It keeps answers short and
turns whole jobs, like a play test or a model swap, into one call.

## Before and after

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tokens-before-after-dark.svg">
  <img alt="Tokens for the same work: 1,001,001 with Roblox's Studio MCP, 268,215 with Studio Lite" src="docs/images/tokens-before-after-light.svg" width="760">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/calls-before-after-dark.svg">
  <img alt="Calls for the same work: 2,300 with Roblox's Studio MCP, 480 with Studio Lite" src="docs/images/calls-before-after-light.svg" width="760">
</picture>

Measured over a million tokens in a generated test place. In one long real session it saved about half. The tools
themselves take longer (34 against 22 seconds per round in the newest version), because every script edit is checked.

## Install

You need Windows, Roblox Studio and Python 3.10 or newer.

1. Get it: `git clone https://github.com/PookiePepelsss/Studio-Lite`
2. Register it, here for Claude Code ([other clients](docs/setup.md#other-mcp-clients)):

   ```powershell
   claude mcp add --scope user studio-lite -- python -I C:\path\to\Studio-Lite\server.py
   ```

3. Open Studio with its MCP setting on, start a new AI session and ask it to work in Studio.

## What you get

- **Code:** find it by topic, read only the lines that matter, undo any edit
- **Checks:** every edit is checked for new mistakes, and the whole place before you publish
- **Play tests:** play, click, take pictures and read errors in one call, on a throwaway save
- **Item tests:** place, sit, hold and break items in one call, with pictures
- **Models:** preview next to the old one, upload, swap, import and optimize
- **Skills:** a [Studio Lite skill](skills/studio-lite/SKILL.md) that maps each job to one short call, plus the [Roblox Luau skills](https://github.com/PookiePepelsss/Roblox-Skills)

## Good to know

- It never publishes your place. It saves it only when asked.
- Uploads go to the Roblox group or user in your [settings](docs/setup.md#configuration).
- Undo copies and settings stay on your PC in `~/.studio-lite`. Nothing is sent anywhere except Roblox.
- Something not working? See [troubleshooting](docs/setup.md#troubleshooting).

## License

MIT, see `LICENSE`.
