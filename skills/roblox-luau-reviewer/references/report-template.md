# Report template

Use this shape. Keep each finding short; the user will act on the top few first.

```
# Review: <system or file names>

Reviewed: <files, with locations>. Not seen: <what you could not read>.
Scanner: <ran / not available>. Method: <read + traced paths>, not run in a live game.

## Summary
<2-3 sentences: overall risk, the single worst problem, and the shape of the fix.>

| ID | Severity | Confidence | File:line | Problem |
|---|---|---|---|---|
| DUP-1 | Critical | Confirmed | Trade.server.luau:48 | Trade removes from A, yields, then adds to B: leaving mid-trade dupes or deletes |
| ... |

## Findings (highest severity first)

### DUP-1 [Critical, Confirmed] Trade is not atomic
**Where:** `Trade.server.luau:48-63`
**What:** <the code behavior, one or two sentences>
**Exploit or cost:** <the concrete attack run, step by step, or the measured/estimated cost>
**Fix direction:** <what to change, not the code>. Reference: `datastore-and-saving.md` / `anti-exploit.md` / `performance.md`

(repeat)

## Passed or not an issue
<things you checked that look sound, so the user knows the coverage>

## Handoff to roblox-luau-programming
Fix order: DUP-1, DUP-2, SEC-1, PERF-1 ...
Files: <list>

Paste this into a session that has the roblox-luau-programming skill:

> Use the roblox-luau-programming skill to fix these review findings in <files>. Keep behavior, naming, and style; minimal diff; no unrelated refactors. Findings: <ID: one-line each, with file:line and the fix direction>. After fixing, state what you ran and what you only traced.

Then ask me to re-review the changed files.

Optional before fixing, paste into a session with roblox-luau-testing:

> Use the roblox-luau-testing skill to write a failing test for each of these findings, named by ID: <IDs>. Run them and report.
```

Rules: IDs are stable (DUP-n, SEC-n, PERF-n, DEP-n) so the fix session and the re-review refer to the same items. Group duplicate occurrences of one pattern into one finding listing every location. Always include "Not seen" and the verification line; never imply the code was executed.
