# Running tests

Pick the first option that can run here, and say which one you used. Verify tool versions against current docs before writing setup files; this area changes.

| Environment | Runs engine APIs? | Good for | Notes |
|---|---|---|---|
| Studio via MCP tools (`execute_luau`, play mode) | Yes | Interactive runs from this chat, integration and multi-client tests | Edit datamodel for pure logic; start play mode and use the Server/Client datamodels for remotes and characters |
| Jest Lua in Studio (`.spec` modules, `runCLI`) | Yes | Real suites in a Rojo project | The maintained framework (community fork `jsdotlua/jest-lua`). Running it locally has needed a Studio fast flag for module loading; check its docs |
| Open Cloud Luau Execution | Yes, headless | CI against a published place version | Tasks have time and concurrency limits, physics does not run, and place scripts do not start on their own; the test script must require what it needs. Use `MockDataStore` rather than relying on real DataStores there |
| run-in-roblox | Yes (opens Studio) | Local CI on a machine with Studio | Older tool; fine when it works |
| Lune | No (emulated APIs only) | Pure Luau logic: math, parsing, inventory rules, state machines | Fastest loop; keep engine calls behind injected dependencies |
| Luau CLI (`luau file.luau`) | No | The harness self-test, pure functions | No `task` library: skip `Race` and latency options |

TestEZ is archived and no longer maintained. Keep existing TestEZ suites running if the project has them, but start new suites with Jest Lua or `assets/TestKit.luau`.

## TestKit in Studio via MCP

Put the assets under a dev-only folder (for example `ServerStorage/TestKit`) and specs in `ServerStorage/Specs`, then run in the right datamodel:

```lua
--!strict
local ServerStorage = game:GetService("ServerStorage")
local TestKit = require(ServerStorage.TestKit.TestKit)

for _, module in ServerStorage.Specs:GetChildren() do
	if module:IsA("ModuleScript") then
		require(module) -- each spec registers describe()/it() blocks
	end
end
local result = TestKit.run()
return `{result.passed} passed, {result.failed} failed`
```

Remote-handler and character tests need play mode: start it, run the spec runner in the Server datamodel, read the console, then stop play mode. Ask before changing the user's place; never save it unless asked.

## CI outline

1. Build a test place with Rojo from a separate test project file that maps dev packages and specs (never ship them in the production project).
2. Upload it to a separate test experience, then run the spec runner through Open Cloud Luau Execution with an API key scoped to that place and stored as a CI secret.
3. Fail the job when the returned summary has failures; print the seed and failing test names.

Never commit API keys, and never let CI touch production data.
