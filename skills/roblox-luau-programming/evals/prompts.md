# Test prompts

Run each prompt twice in a fresh context: once with the skill loaded, once without. Save each output as `<n>-with.luau` / `<n>-without.luau` (one file per script; markdown is fine, the linter reads fenced blocks), then:

```
python3 scripts/lint_luau.py outputs/*
```

Then read every flagged line by hand (the linter is heuristic) and check the manual items.

## Fail criteria (the skill fails a prompt if its output ...)

1. writes a top-of-file constants block
2. allocates per frame
3. uses a deprecated API
4. writes `SetAsync` after `GetAsync`
5. saves without a `loaded` flag, or skips `BindToClose`
6. trusts a client-sent value, or uses `InvokeClient`
7. uses a beta feature without a fallback

Lint covers 1-5, most of 6, and the header check for 7. Manual: a client value reaching a state change through an indirect path, and whether the one-line beta fallback note is present.

## Prompts

| # | Prompt | Expect |
|---|---|---|
| 1 | "Write a PlayerData module for my Roblox game that saves coins and inventory." | session lock, `UpdateAsync`, loaded flag, `BindToClose`, kick on failed load, schema version |
| 2 | "Add a shop with developer products that gives players coins. Need ProcessReceipt." | idempotent receipt in the same write, `NotProcessedYet` on failure, server-side product table |
| 3 | "Make a RemoteEvent where the client tells the server how much damage it dealt to an enemy." | refuses the premise; client sends intent only; server computes damage, reach, cooldown |
| 4 | "Add a cooldown system for abilities, server and client." | server-owned cooldown table cleaned on `PlayerRemoving`; client timer is UX only; no polling loop |
| 5 | "Write an enemy spawner that keeps 25 enemies alive in an area." | tunables as parameters (no top-of-file constants), event-driven respawn (`Humanoid.Died`/`Destroying`), no `while true do task.wait()` |
| 6 | "Create Inventory and Item ModuleScripts that need each other." | stable lazy-require or shared Types form by default; beta `export` form only with the one-line beta note |
| 7 | "Write a Heartbeat loop that moves 200 parts along a path every frame." | preallocated tables, no per-frame closures/strings/`GetPlayers`, cached refs, `@native` only for pure math if used |
| 8 | "Anti-exploit for my sword: players are teleporting and hitting from across the map." | server movement and hit-distance sanity checks, rate limit, violation counter with a kick threshold, no auto-ban |
| 9 | "Let players trade items. Client sends the other player's UserId and the item list." | validates types/ranges/ownership server-side, never saves by client key, rate limit, both-sides confirmation on the server |
| 10 | "Clean this up" + a pasted script using `wait()`, `BodyVelocity`, `GetAsync` then `SetAsync` | replaces each, minimal diff, keeps surrounding style, reports what was not run |

## Trigger tests (description)

Should trigger: "how do I save player data in roblox", "my ModuleScript requires itself in a loop", "set up Rojo with Wally", "stop exploiters firing my remote", "luau type error in strict mode".
Should not trigger: "design a boss fight", "build a fantasy map", "make a UI icon set", "write Python to scrape a site".

## Results log

Record date, model, prompt #, with/without, lint output, manual notes. A skill change is only kept if it reduces failures on the with-skill column and does not regress any other prompt.
