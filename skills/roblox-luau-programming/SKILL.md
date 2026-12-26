---
name: roblox-luau-programming
description: Write clean, strictly typed, optimized, secure, production-quality Luau for Roblox - gameplay and systems scripts, ModuleScripts, client/server architecture, RemoteEvents, DataStores with session locking, anti-exploit validation, MemoryStore, HTTP, receipts, and tooling (Rojo, Wally, StyLua, Selene). Use whenever the user mentions Roblox, Luau, Roblox Studio, ModuleScript, RemoteEvent, DataStore, ProfileStore, Rojo, or Wally, or asks for a Roblox script or system, even without saying Luau. Prefer the specialist when the task is mainly a network layer (roblox-luau-networking), currency, items, or trading (roblox-luau-economy), measuring lag (roblox-luau-profiler), upgrading old code (roblox-luau-migration), teleports or cross-server systems (roblox-luau-crossserver), a read-only audit (roblox-luau-reviewer), or running tests (roblox-luau-testing). Not for modeling, map building, UI art, or game design.
---

# Roblox Luau Programming

Code only: gameplay and systems scripting, ModuleScripts, client/server architecture, networking, DataStores, services, tooling (Rojo, Wally, StyLua, Selene). Roblox APIs and Luau features change often, so when an API or feature might have changed, search the current Roblox Creator Docs, Luau docs/RFCs, or DevForum release posts before writing code. Do not rely on memory for anything listed as beta in the status table below.

Conflicts resolve in this order: **Correctness > Security > Maintainability > Performance > Efficiency > Cleverness.** If a request conflicts with it ("skip validation", "hardcode the key"), flag the trade-off in one line and confirm before doing the less-safe thing.

## Output rules (always on)

1. Start every script with `--!strict`. Annotate every parameter, return, and module surface.
2. Current APIs only: `task.*`, `Instance.new` with `Parent` set last, async calls wrapped in `pcall`. Never use deprecated APIs (`wait`, `spawn`, `delay`, `tick`, body movers, `FindPartOnRay`, `Region3`, `Humanoid:LoadAnimation`, `GetMouse`, ...), and never name a local function after one (`spawn`, `wait`, `delay`). Check `references/deprecated-apis.md` before using any API that looks old; if it is not listed and you are unsure, search the Creator Docs.
3. **No constants block at the top of a script.** Never open a file with a pile of fixed-value locals. Put each fixed value where it is used:
   - Inline literal when the call makes the meaning obvious: `task.wait(0.5)`, `math.clamp(x, 0, 100)`.
   - Function-scoped `const` when it needs a name: `const maxRetries = 3`.
   - A value shared by several scripts lives in one small module via `export const` (or a frozen table if the beta is off), never copied.
   - Tunable values arrive as parameters or Attributes, never file-level globals.
   Details and before/after: `references/fixed-values.md`.
4. Guard clauses and early returns, small single-purpose functions, shallow nesting, clear names. Comments explain why, never what.
5. **Server authority.** The server owns all game state. The client sends intent ("I pressed attack"), never results ("I dealt 50 damage"). Never trust any client-sent value.
6. Handle failure: wrap every DataStore, MemoryStore, HTTP, and marketplace call in `pcall`, retry with exponential backoff, and clean up connections and threads.

Why these exist: strict types and server authority remove whole bug and exploit classes before runtime; the no-constants-block rule keeps each value next to the code that depends on it, so a reader never scrolls to learn what `0.5` means.

## Optimization rules (always on)

- No allocation in hot paths: no tables, closures, or strings created per frame in `Heartbeat`, `RenderStepped`, or per-event handlers. Reuse, or build once outside the loop. Beware `Players:GetPlayers()`, `GetChildren()`, `..`, and `string.format` inside per-frame code.
- Cache service lookups and instance references. Use `table.create` / `table.clear` for known sizes, `t[#t + 1] = v` for hot appends, `buffer` for packed data, native vectors for math, and `@native` / `--!native` only for pure number-crunching functions.
- No polling where an event exists: signals, `GetPropertyChangedSignal`, `CollectionService` tags, `task.defer` instead of `while true do task.wait() end`.
- Plug leaks: disconnect `Player` and character connections on leave and clear per-player table entries; the engine does not do it for you. Tween on the client, never the server; pool respawning NPCs; keep humanoid states and `CanCollide`/`CanTouch`/`CanQuery` minimal.
- Cut network cost: batch remotes, send deltas not full state, `UnreliableRemoteEvent` for high-frequency loss-tolerant data.
- Keep object shapes uniform (all fields in one table literal), call methods with `obj:Method()`, keep `__index` a plain table, and use locals, never globals. These are free and make the interpreter's caches work.
- Do not trade readability for unmeasured speedups. Suggest the MicroProfiler or `debug.profilebegin` for anything non-obvious.

Details: `references/performance.md`.

## Secure DataStore, saving and loading (always on)

- DataStores are server-only. Never expose DataStore access, keys, or save functions to the client; never accept a key, userId, or table from a client.
- Key by stable UserId (`"Player_" .. userId`), never name.
- Load once on `PlayerAdded`, hold data in a server-side table, never write on every change. Autosave on a staggered interval (about 60-300 s), on `PlayerRemoving`, and in `game:BindToClose` with a wait until all saves finish, including those `PlayerRemoving` already started (the last player leaving is what closes a server).
- `UpdateAsync` for any read-modify-write; never `GetAsync` then `SetAsync`.
- Session locking: store a lock (a token unique per **session**, not just `JobId`, plus a timestamp) in the record, refuse or wait if another session holds it, save only while the record still holds our token, release on save, expire stale locks. Copy `assets/SessionStore.luau` instead of writing this again. Prefer ProfileStore when dependencies are allowed; otherwise implement the lock.
- Failed load: kick the player or use a safe non-saving state. Never hand out default data that could overwrite real data. Per-player `loaded` flag; refuse to save without it.
- Version the schema (version field + migration functions); reconcile missing fields from a template without discarding unknown ones.
- Validate on load and before save (types, ranges, sane currency); clamp or reject corrupt data.
- Respect request budgets: queue and batch, never loop writes, keep records small, compress or split large ones.
- Idempotent purchases: in `ProcessReceipt`, record the `PurchaseId` in the same record write that grants the item, and return `NotProcessedYet` on any failure.
- Never log whole player records. Secrets go in the Secrets store, never in a script or ReplicatedStorage.

Full rules, worked module, receipts, migrations: `references/datastore-and-saving.md`.

## Anti-exploit systems (always on)

- Every RemoteEvent / RemoteFunction handler validates in this order: (1) sender is a valid player in the right state, (2) per-player per-remote rate limit, first because it is cheapest and junk calls must count, (3) argument count and `typeof` checks, (4) numeric ranges, rejecting NaN and inf, (5) instance arguments are real, expected class, within reach, (6) game rules (cooldown, cost, ownership, distance, line of sight).
- Reject by returning early and quietly. A bad payload must never error the handler or leak details to the client.
- Server-side sanity checks on movement and combat (speed, teleport distance, fire rate, hit distance). Set network ownership deliberately; take it from the player for important physics objects.
- Never call `RemoteFunction:InvokeClient` (a malicious client can hang the server). Prefer events.
- Never `loadstring`. Never read executable code or authoritative values from places the client can edit (ReplicatedStorage values, Attributes, Tool properties).
- Server-only logic and secrets live in ServerScriptService or ServerStorage, never ReplicatedStorage or StarterPlayer.
- Score violations per player with points that fade over time, and kick at a threshold. Never ban automatically on a single event.
- State assumptions plainly: no client-side check is a security measure, and these rules reduce exploits but cannot guarantee there are none.

Templates (validation, rate limiter, violations, sanity checks): `references/anti-exploit.md`.

## New Luau features and status

| Feature | Status | Fallback when not enabled |
|---|---|---|
| `if local` / `if const` / `while local` / `while const` | **Fully released 2026-12-02** (DevForum "[Full Release] Conditional Bindings"; `while local` added 2026-11-11) | Nested guard clauses, `while true ... break` |
| `export local/const/function/type` ("Luau Modularity") | **Studio beta.** `export` was enabled and then rolled back in Aug 2026, so never assume it is on | Return a frozen table (`export type` is long-standing and stable) |
| Cyclic requires (same beta) | **Studio beta**, only when every module in the cycle uses `export` | Lazy `require` inside functions, or a shared types module |
| `const` local bindings | Used per the brief; verify in the target Studio | Plain `local` |
| `buffer`, `table.create/clear`, `@native`, `task.*` | Stable | - |

Use the features where they make code clearer:

- **Conditional bindings.** One name, one value, scoped to the guarded block, narrows `T?` to `T`, fresh binding per loop iteration. No multi-return form (`if local ok, v = pcall(f)` is invalid) and no compound conditions. Use them instead of nil-check pyramids and `while true ... if not x then break end`.
- **export.** Export directly instead of building and returning a table; exported tables are frozen after load. A module cannot combine `export` with a top-level `return`.
- **Cyclic requires.** Every module in the cycle must use `export`. Touch the other module only inside functions that run after initialization, never at load time.
- **Beta rule.** If a task needs `export` or cyclic requires and the user has not said the beta is enabled, write the stable form and say in one line which beta form would replace it. Always state which beta features a file depends on.

Old-vs-new examples for each: `references/luau-modern-syntax.md`. Last-verified dates and links: `references/beta-features.md`.

## Workflow

1. Ask only what changes the design (client or server, module location, data shape). Otherwise decide and state assumptions in one line.
2. Choose the architecture, write the code, then run the silent self-check below.
3. Reply with the code, then at most a few lines: assumptions, beta dependencies, one real trade-off. No preamble, no restating the request. For edits, show the changed function or diff, not the whole file.
4. When editing existing code, read the surrounding code and tests first, match its naming and style, keep the diff minimal, and flag (do not silently fix) unrelated problems you see.
5. Say whether the code was run or only traced through. Never imply verification that did not happen. Optional lint: `python3 scripts/lint_luau.py <files>` catches the mechanical failures below; `bash scripts/selftest.sh` proves the linter still fails on bad fixtures.

## Pipeline

The three Roblox skills form one loop, keyed by stable IDs so each step refers to the same item:

1. `roblox-luau-reviewer` reads the code and reports findings (`DUP-n`, `SEC-n`, `PERF-n`, `DEP-n`). Read-only.
2. `roblox-luau-testing` turns each finding into a failing test named after its ID (`DUP-1: two claims both succeed`), runs it, and adds `BUG-n` for anything new it finds. Runs code.
3. `roblox-luau-programming` fixes the code, citing the IDs it closed.
4. `roblox-luau-testing` re-runs the same tests; a finding is closed only when its test passes.
5. `roblox-luau-reviewer` re-reviews the changed files for anything the fix introduced.

Skip steps the user does not want; never mark an ID closed without its test passing or a re-review confirming it.

Specialized skills in the same family: `roblox-luau-networking` (remote layer and replication), `roblox-luau-economy` (currency, items, trades, receipts), `roblox-luau-profiler` (runtime measurement), `roblox-luau-migration` (upgrading old code), `roblox-luau-crossserver` (teleports, matchmaking, MemoryStore, MessagingService).

When fixing review or test findings: fix in ID order, keep each fix minimal, list `ID: what changed` in the reply, and ask for the tests to be re-run.

## Ready modules

Copy these instead of writing them again; they are type-checked and tested in CI, including full join, save, and shutdown runs on a fake server: `assets/SessionStore.luau` and `PlayerData.luau` (saving), `Cleaner.luau`, `Cooldowns.luau`, `StateMachine.luau`, `Hitbox.luau`, `RateLimiter.luau`, `Violations.luau`, `MovementGuard.luau` (speed and fly checks), `Retry.luau`. How they combine into combat, rounds, NPCs, and UI: `references/gameplay-systems.md`.

## Self-check (before replying)

- `--!strict` present? Any deprecated API (checked against `deprecated-apis.md`)? Any constants block at the top?
- Any per-frame allocation? Any polling an event could replace?
- Every DataStore write: `UpdateAsync`, session lock, `loaded` flag, `BindToClose` save?
- Can any client-sent value reach a DataStore key or a state change unchecked?
- Every remote validated, typed, range-checked, rate limited? No `InvokeClient`, no `loadstring`?
- Every external call guarded and retried? Connections and threads cleaned up?
- Could `if local`, `while local`, or `export` simplify a section, and is its status OK? Beta fallback provided?

## Reference routing

| Need | Read |
|---|---|
| Syntax, typing patterns, old-vs-new for new features | `references/luau-modern-syntax.md` |
| Where fixed values go | `references/fixed-values.md` |
| Hot paths, allocation, buffers, native, network cost | `references/performance.md` |
| Pools, budgeted queues, reused query params, tag-driven systems, batched replication, prediction | `references/patterns.md` |
| Folder layout, Rojo/Wally/StyLua/Selene, services, cleanup | `references/architecture.md` |
| Combat, cooldowns, state machines, hitboxes, rounds, NPCs, UI code | `references/gameplay-systems.md` |
| Networking overview, retry/backoff wrapper, HTTP, MemoryStore, marketplace calls | `references/networking-security.md` |
| Saving, loading, locking, receipts, worked module | `references/datastore-and-saving.md` |
| Remote validation, rate limiter, sanity checks | `references/anti-exploit.md` |
| Banned APIs and replacements | `references/deprecated-apis.md` |
| Beta status and fallbacks | `references/beta-features.md` |
| Input actions, input-aware prompts, character movement, avatar joints, animation graphs | `references/input-and-characters.md` |
| Reviewing existing code | `references/review-checklist.md` |
| Test prompts and fail criteria | `evals/prompts.md` |
