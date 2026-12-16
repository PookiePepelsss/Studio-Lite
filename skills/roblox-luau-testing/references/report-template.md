# Test report template

```
# Test report: <system>

Ran: <environment: Studio MCP / Jest Lua / Open Cloud / Lune / not run>, <date>, seed <n>.
Result: <passed> passed, <failed> failed, <written-not-run> written but not run.
Not covered: <what automation could not reach; see manual checklist>.

## Bugs found (highest severity first)

### DUP-1 or BUG-1 [Critical] <one-line title>  (reviewer ID if it came from a review, else BUG-n)
Test: `<suite > test name>`
Repro: <minimal steps or the test body>
Expected: <invariant>
Observed: <actual state>
Likely cause: <file:line, if traced>

## Passing coverage
<what is now protected by tests>

## Handoff to roblox-luau-programming
Fix order: BUG-1, BUG-2 ...
Paste into a session with that skill:
> Use the roblox-luau-programming skill to fix these failing tests in <files>: <BUG-n: one line each>. Keep behavior and style; minimal diff. Then I will re-run the tests.

Re-run command: <exact command or MCP steps>
```

Never mark a bug fixed until its test has been re-run and passes. Never report a test as passed if it was only written.
