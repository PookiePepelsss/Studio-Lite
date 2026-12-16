# Migration plan and report

```
# Migration: <game or folder>

Inventory: <files scanned>, <deprecated API hits by type>, <non-strict files>, <unsafe saves>, <polling loops>, <TestEZ suites>.

## Steps (each shippable on its own)
| # | Step | Files | Risk | Verify by | Roll back by |
|---|---|---|---|---|---|
| 1 | API swaps: wait/spawn/delay | 14 | Low | Play test + existing tests | Revert commit |
| 2 | --!strict leaf modules | 9 | Low | Type check clean, play test | Revert commit |
| 3 | Saves to UpdateAsync + session lock | 2 | High | MockDataStore tests with real-shaped records, test place rollout | Restore previous place version; old data untouched |

## Behavior differences found
- <file:line>: spawn relied on delayed start -> task.defer

## Existing bugs found (not fixed in this migration)
- <ID>: <one line>

## Status
Done: <steps>. Verified: <how>. Not verified: <what>. Remaining: <steps>.
```
