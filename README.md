# Studio Lite

**Let an AI agent work in Roblox Studio with far fewer tokens and calls.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Windows](https://img.shields.io/badge/platform-Windows-0078d4)

Studio Lite is a small MCP server that sits in front of Roblox's own Studio MCP. It keeps answers short and
turns whole jobs, like a play test or a model swap, into one call.

## Before and after

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tokens-with-skill-dark.svg">
  <img alt="Tokens for the same work: 1,500,797 with Roblox's Studio MCP, 409,893 with Studio Lite" src="docs/images/tokens-with-skill-light.svg" width="760">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/calls-with-skill-dark.svg">
  <img alt="Calls for the same work: 3,450 with Roblox's Studio MCP, 450 with Studio Lite" src="docs/images/calls-with-skill-light.svg" width="760">
</picture>

Measured over 1.5 million tokens in generated test places, by a [script](docs/benchmark.py) that does the same jobs both ways and
follows the [Studio Lite skill](skills/studio-lite/SKILL.md). Loading the skill is counted. In one long real session it saved about
half. The tools themselves take longer (36 against 24 seconds per round), because every script edit is checked.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="The AI agent sends one call to Studio Lite. Studio Lite makes the small calls to Roblox's StudioMCP.exe, which drives Roblox Studio, and sends back a short answer. Script copies, undo copies and long answers stay in ~/.studio-lite on your PC." src="docs/images/architecture-light.svg" width="760">
</picture>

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
