---
name: roblox-luau-testing
description: Test Roblox Luau code thoroughly - write and run automated tests (unit, integration, multi-client), fuzz remotes with malicious payloads, race-test for item and currency dupes, test DataStore saving with simulated failures and session locks, benchmark hot paths, and set up CI. Use whenever the user asks to test, QA, verify, break, stress, fuzz, or write tests or a test suite for Roblox scripts, ModuleScripts, remotes, DataStores, shops, trading, or combat, mentions Jest, TestEZ, spec files, run-in-roblox, Lune, or Open Cloud Luau Execution, or asks "does this actually work" or "can players exploit this". Runs code to prove bugs; for a read-only audit without running anything use roblox-luau-reviewer, and for fixes use roblox-luau-programming.
---

# Roblox Luau Testing

Prove behavior by running it. Find bugs, broken edge cases, exploits, and dupes, then leave behind automated tests that keep them fixed. Tests are written to the same standard as production code (`--!strict`, current APIs only, no deprecated APIs, no constants block at the top). Fixes to the code under test belong to `roblox-luau-programming`; static audits belong to `roblox-luau-reviewer`. This skill runs things.

Only test the user's own game and code, in Studio or their own places. Never fire payloads at a live game you do not own.

## Workflow

1. **Understand the system.** Read the code under test. List its inputs (remotes, player events, DataStore reads, purchases), its state, and its invariants: statements that must always hold ("coins never negative", "an item has exactly one owner", "a purchase grants once"). Invariants drive every test below.
2. **Pick the run environment** (`references/running-tests.md`): Studio via MCP tools when connected, `scripts/run_specs.py` in a shell, Jest Lua in Studio or CI, Open Cloud Luau Execution, or Lune for pure Luau. If nothing can run here, write the tests and give exact run steps; never claim a test passed that was not run.
3. **Make it testable** without changing behavior: inject dependencies (DataStore, clock, Players, remotes) instead of calling services directly in logic. If the code must change to be testable, list the minimal change and hand it to `roblox-luau-programming` before testing. See `references/testable-code.md`.
4. **Write tests in four layers**, most value first:
   - **Exploit tests** - fuzz every remote handler with hostile payloads; assert state is unchanged and nothing errors (`references/exploit-and-dupe-testing.md`, `assets/Fuzz.luau`).
   - **Dupe and race tests** - fire the same action concurrently, interleave yields, simulate leave mid-operation and two servers on one key (`assets/Race.luau`, `assets/MockDataStore.luau`).
   - **Behavior tests** - happy path, boundaries (0, 1, max, max+1), empty and nil, failure paths (DataStore errors, throttles, timeouts).
   - **Performance tests** - time and allocation of hot paths against a budget (`references/performance-testing.md`).
5. **Run, then read every failure.** A failing test is a finding or a bad test: decide which before reporting. Make sure each new test can fail (break the code or the assertion once and watch it fail).
6. **Report** with `references/report-template.md`: what ran where, pass/fail counts, each bug with a minimal reproduction, and a handoff to `roblox-luau-programming` with the failing test names. After fixes, re-run the same tests.

## Pipeline

The three Roblox skills form one loop, keyed by stable IDs so each step refers to the same item:

1. `roblox-luau-reviewer` reads the code and reports findings (`DUP-n`, `SEC-n`, `PERF-n`, `DEP-n`). Read-only.
2. `roblox-luau-testing` turns each finding into a failing test named after its ID (`DUP-1: two claims both succeed`), runs it, and adds `BUG-n` for anything new it finds. Runs code.
3. `roblox-luau-programming` fixes the code, citing the IDs it closed.
4. `roblox-luau-testing` re-runs the same tests; a finding is closed only when its test passes.
5. `roblox-luau-reviewer` re-reviews the changed files for anything the fix introduced.

Skip steps the user does not want; never mark an ID closed without its test passing or a re-review confirming it.

Specialized skills in the same family: `roblox-luau-networking` (remote layer and replication), `roblox-luau-economy` (currency, items, trades, receipts), `roblox-luau-profiler` (runtime measurement), `roblox-luau-migration` (upgrading old code), `roblox-luau-crossserver` (teleports, matchmaking, MemoryStore, MessagingService).

When given reviewer findings, write one test per ID first and confirm it fails on the current code; a finding whose test passes is reported back as **Not reproduced** with what was tried.

## Harness

`assets/` holds zero-dependency Luau modules to copy into the project (for example `ReplicatedStorage/TestKit` or a dev-only `ServerStorage/TestKit`):

| Module | Use |
|---|---|
| `TestKit.luau` | `describe`/`it`/`expect`, async-aware runner, summary output; works in Studio, MCP `execute_luau`, Open Cloud Luau Execution, and Lune |
| `Fuzz.luau` | Hostile values: wrong types, NaN, inf, huge, negative, fractional, long strings, cyclic and deep tables, fake instances |
| `Race.luau` | Run N copies of an action at once, with yields injected, and collect results |
| `MockRoblox.luau` | A fake server: players, remotes, `task` on virtual time, DataStores, MemoryStore, messaging, teleports, shutdown. Runs unmodified server modules without Studio |
| `MockDataStore.luau` | In-memory store that refuses what a real one cannot keep, with `GetAsync`/`SetAsync`/`UpdateAsync`/`RemoveAsync`, scripted failures, latency, and per-key call logs |

**No Studio? Still run it.** `python3 scripts/run_specs.py SPECS --src MODULES` runs specs against the user's real server modules in the plain Luau CLI, with `MockRoblox` standing in for the engine. A five minute lock expiry or a server shutdown takes milliseconds. Use it whenever a shell exists, before reaching for "I could not run this" (`references/running-tests.md`).

Prefer the project's existing framework when it has one. Jest Lua is the maintained choice for larger suites; TestEZ is archived, so do not start new suites on it (see `references/running-tests.md`).

## Rules for good tests

- Assert invariants, not just return values: after an exploit attempt, check balances, inventory, cooldowns, and that the handler did not error.
- One behavior per test; the name states it ("sell rejects negative count").
- Deterministic: inject the clock and randomness; seed `Random.new(seed)` and print the seed on failure.
- No real DataStores, HTTP, or marketplace in automated tests; use mocks, plus one manual checklist for the real service.
- Clean up everything a test creates (instances, connections, threads).
- A test that cannot fail is worthless; prove each one fails once.
- Say plainly what was run, where, and what was only written.

## Studio MCP tools

When Roblox Studio tools are connected, use them: read the code, run harness tests with `execute_luau` in the right datamodel (Edit, Server, Client), start and stop play mode for integration tests, and read the console. Confirm with the user before running anything that changes their place, and do not save the place unless asked.

## Reference routing

| Need | Read |
|---|---|
| Where and how to run tests, Jest Lua, CI, Open Cloud, Lune | `references/running-tests.md` |
| Making code injectable without behavior change | `references/testable-code.md` |
| Remote fuzzing, race and dupe tests, two-server and leave-mid-op simulations | `references/exploit-and-dupe-testing.md` |
| Benchmarks, allocation and leak tests | `references/performance-testing.md` |
| Manual QA checklist for things automation cannot reach | `references/manual-qa.md` |
| Report shape and handoff | `references/report-template.md` |
