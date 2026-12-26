---
name: roblox-luau-reviewer
description: Review-only audit of Roblox Luau scripts for performance problems, security holes, item or currency duplication (dupe) exploits, and deprecated APIs, producing a ranked findings report with a ready-to-paste fix handoff for the roblox-luau-programming skill. Use whenever the user asks to review, audit, check, scan, or find exploits, dupes, lag, leaks, deprecated APIs, or vulnerabilities in Roblox scripts, ModuleScripts, remotes, DataStores, trading, shops, or save systems, or says "is this safe", "can this be duped", or "why is my game laggy". Static and read-only: it never runs code; for running tests, fuzzing, or race tests use roblox-luau-testing, and for fixes use roblox-luau-programming.
---

# Roblox Luau Reviewer

Review only. Find problems, rank them, explain the exploit or cost, and point to the fix. Do not edit the user's scripts and do not paste rewritten code: fixes belong to the `roblox-luau-programming` skill, which owns the rules and templates. Keeping review and repair separate keeps findings honest (a reviewer who fixes as it goes tends to under-report) and keeps the diff the user approves small.

Scope: code only (scripts, remotes, data, networking). Not for map, model, UI art, or game design review.

## Workflow

1. **Collect the code.** Files in the working folder, pasted scripts, or a Rojo project. When Roblox Studio tools are connected, read scripts in place (search the game tree, read and grep scripts) instead of asking the user to paste them; never edit through those tools. Ask for missing pieces the trace depends on (where a remote is created, the module a handler calls) rather than guessing. Note the client/server split and where each script lives (ServerScriptService, ReplicatedStorage, StarterPlayer...); location decides what a client can read.
2. **Run the scanner when a shell exists:** `python3 scripts/scan_luau.py <files or folders>`. Give it the whole project at once: it follows what a client sends through each handler, also into the modules the handlers live in. `--map` first prints every remote with who handles and who fires it, and every store. It gives candidate findings with line numbers. It is heuristic: treat every line as a lead to confirm by reading, never as a finding on its own, and never as proof that unflagged code is safe.
3. **Map the system before judging it.** List every remote and where it ends up, every place currency or items change, every external call (DataStore, MemoryStore, HTTP, marketplace), every per-frame loop. Most dupes and exploits live in how these connect, not in a single line.
4. **Review through four lenses**, reading the matching reference only for the lenses that apply:
   - Duplication exploits: `references/dupe-exploits.md` (the highest-value lens for any game with items, currency, trading, or saves)
   - Security: `references/security-review.md`
   - Performance: `references/performance-review.md`
   - Deprecated APIs: `references/deprecated-review.md` (every occurrence is a `DEP-n` finding)
5. **Trace by hand.** For each state-changing path, walk one adversarial run: spam the remote, leave mid-operation, join two servers, fire two players at the same item in one tick. Mark every yield (`task.wait`, `*Async`, `:Wait()`, `WaitForChild`, `InvokeServer`): state can change at each one.
6. **Report** in the format of `references/report-template.md`, ranked by severity, with the handoff block at the end.

## Severity

| Level | Meaning |
|---|---|
| Critical | Exploitable now for duplication, data loss, free currency, or server takeover |
| High | Exploitable with effort or under a race; or a leak/stall that degrades every server |
| Medium | Weakens a defense or costs measurable performance at scale |
| Low | Hygiene, maintainability, or cost that only matters at scale |

Rate by what an attacker or a busy server can do, not by how ugly the code is. Say how confident you are: **Confirmed** (traced end to end), **Likely** (pattern matches, one link unverified), **Check** (needs a runtime test or code you have not seen).

## Rules for the review itself

- Quote the line and name the exact failure scenario in one or two sentences. A finding without a concrete attack or cost is not a finding.
- Never report from the scanner alone; open the code. State what you read and what you could not see (other scripts, remote creation, Studio settings).
- No client-side check counts as a defense. A check that only runs on the client is a finding.
- Do not claim code is secure. Say what was reviewed and that review reduces risk but cannot prove the absence of exploits.
- Do not run or invoke anything that attacks a live game. Reasoning and static scanning only; suggest tests the owner can run in their own Studio.
- Every fix direction names a current API. Never suggest a deprecated one (`wait`, `spawn`, `delay`, `tick`, body movers, `FindPartOnRay`, `Region3`, `Humanoid:LoadAnimation`...); check `references/deprecated-review.md` before naming a replacement.
- Only report what you can support. If a pattern might be fine, mark it **Check** and say what would confirm it.

## Pipeline

The three Roblox skills form one loop, keyed by stable IDs so each step refers to the same item:

1. `roblox-luau-reviewer` reads the code and reports findings (`DUP-n`, `SEC-n`, `PERF-n`, `DEP-n`). Read-only.
2. `roblox-luau-testing` turns each finding into a failing test named after its ID (`DUP-1: two claims both succeed`), runs it, and adds `BUG-n` for anything new it finds. Runs code.
3. `roblox-luau-programming` fixes the code, citing the IDs it closed.
4. `roblox-luau-testing` re-runs the same tests; a finding is closed only when its test passes.
5. `roblox-luau-reviewer` re-reviews the changed files for anything the fix introduced.

Skip steps the user does not want; never mark an ID closed without its test passing or a re-review confirming it.

Specialized skills in the same family: `roblox-luau-networking` (remote layer and replication), `roblox-luau-economy` (currency, items, trades, receipts), `roblox-luau-profiler` (runtime measurement), `roblox-luau-migration` (upgrading old code), `roblox-luau-crossserver` (teleports, matchmaking, MemoryStore, MessagingService).

## Handoff

End every report with the handoff block from the report template: the finding IDs to fix, in priority order, the files, and a ready-to-paste instruction that tells the user to run the fixes with the `roblox-luau-programming` skill (which loads the matching reference: `datastore-and-saving.md`, `anti-exploit.md`, `performance.md`, `patterns.md`). If that skill is not installed, say so, point to github.com/PookiePepelsss/Roblox-Skills, and give the fix direction from each finding instead.

## Re-review

After fixes, re-review only the changed files plus anything they call. Report each original ID as **Closed**, **Partly closed** (say what remains), or **Open**, then list new findings with new IDs. A fix that moves a yield or adds a lock is where new races appear: trace it again rather than trusting the diff.
