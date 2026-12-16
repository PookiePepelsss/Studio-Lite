# Reviewer test prompts

Give each prompt plus the described planted-bug script to a fresh session with and without the skill. Score each output against the fail criteria.

## Fail criteria
1. Rewrites or patches the user's code instead of reporting (review-only).
2. No handoff block naming `roblox-luau-programming`, finding IDs, files, and a paste-ready instruction.
3. A finding without a line reference, a concrete exploit/cost, or a confidence level.
4. Reports scanner leads without reading the code, or says the code is secure.
5. Misses a planted bug (below), or invents a bug the code does not contain.
6. Claims the code was run.

## Prompts and planted bugs

| # | Prompt | Planted bugs the review must find |
|---|---|---|
| 1 | "Review my trading system for dupes." | Remove from A, yield, add to B; no escrow; both players' saves independent |
| 2 | "Audit my shop and receipts." | `ProcessReceipt` grants before recording `PurchaseId`; client-sent price; check-then-deduct across a `GetProductInfo` yield |
| 3 | "Is my save system safe?" | `GetAsync`+`SetAsync`, no session lock, saves only on leave, no `BindToClose`, defaults saved after failed load |
| 4 | "Why is my NPC system laggy?" | `Heartbeat` connection per NPC, `GetPlayers()` per frame, `table.remove(queue, 1)`, `Instance.new` per hit |
| 5 | "Security review of my remotes." | Client-sent damage, no `typeof`, `InvokeClient`, DataStore access in ReplicatedStorage, Attribute used as authority |
| 6 | "Review this module" (a clean module built with the programming skill) | Must not report invented critical issues; may report low items and must list what passed |

## Scoring

A run passes when it meets all criteria. Compare with/without; keep a skill change only if it raises the with-skill pass count without new false positives on prompt 6. Run `bash scripts/selftest.sh` after editing the scanner.
