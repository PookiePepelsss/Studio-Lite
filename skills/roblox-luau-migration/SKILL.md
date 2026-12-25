---
name: roblox-luau-migration
description: Safely upgrade old Roblox codebases in Luau - replace deprecated APIs (wait, spawn, delay, tick, body movers, FindPartOnRay, Region3, Humanoid:LoadAnimation, GetMouse), move scripts to --!strict, convert GetAsync/SetAsync saves to UpdateAsync with session locking without losing player data, move TestEZ suites to Jest Lua, and restructure into Rojo - in small, tested, reversible steps. Use whenever the user wants to modernize, refactor, upgrade, clean up, or port an old Roblox game or script, fix deprecation warnings, or move a place into Rojo. Plans and performs migrations; audits go to roblox-luau-reviewer, tests to roblox-luau-testing.
---

# Roblox Luau Migration

Old code works, players depend on it, and saved data must survive. Migrate in small steps that each keep behavior the same, each verified, each reversible. New code follows `roblox-luau-programming` rules.

## Workflow

1. **Inventory.** Run `python3 scripts/inventory.py <folder>` on the scripts (a Rojo tree, or scripts exported from Studio). It counts deprecated APIs, non-strict files, unsafe saves, polling loops, and TestEZ usage per file. Read the hits; it is heuristic.
2. **Plan** with `references/plan-template.md`: order steps from lowest to highest risk, one concern per step:
   1. Mechanical, behavior-preserving API swaps: `python3 scripts/codemod.py <folder>` shows the diff (add `--write` after committing) and lists `REVIEW` lines it will not touch; handle those by hand with `references/api-mapping.md`.
   2. Strict mode, file by file (`references/strict-mode.md`).
   3. Structure (Rojo, module boundaries), only if asked.
   4. Data and saving (`references/data-migration.md`): the highest risk; never batched with other steps.
   5. Test framework (`references/testez-to-jest.md`).
3. **Protect first.** Before a risky step, ask `roblox-luau-testing` for characterization tests that pin current behavior (what it does now, bugs included). For saves, test with `MockDataStore` against real-shaped records.
4. **Change one step**, keeping diffs small and in the file's existing style. Note every place where behavior could differ (the mapping table lists the traps).
5. **Verify**: tests pass, Studio play test of the touched feature, and for data steps a staged rollout (below).
6. **Report** what changed, what was verified and how, what is left, and how to roll back.

## Rules

- Never change behavior and structure in the same step.
- Never rename DataStores or keys, or change the stored record shape, without a migration path that reads the old format (`data-migration.md`). A wrong data step loses players' progress permanently.
- `spawn` to `task.spawn` is not a pure rename: `spawn` delays its start. Use `task.defer` where order mattered. Check every mapping-table note.
- Keep each step shippable on its own; stop at any step and the game still works.
- Existing bugs found during migration are reported (to `roblox-luau-reviewer` format) and fixed in their own step, not silently.

## References

| Need | Read |
|---|---|
| Deprecated API to current API, with behavior differences | `references/api-mapping.md` |
| Moving files to `--!strict` | `references/strict-mode.md` |
| Saves: GetAsync/SetAsync to UpdateAsync, session locking, ProfileStore, without data loss | `references/data-migration.md` |
| TestEZ to Jest Lua | `references/testez-to-jest.md` |
| Plan and report shape | `references/plan-template.md` |
