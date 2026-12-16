# Limits and budget math

Verify against the Creator Docs before relying on exact numbers; Roblox raises these from time to time. Last checked 2026-12-16.

## MessagingService

| Limit | Value |
|---|---|
| Message size | 1 kB (1,024 characters) |
| Topic name | 80 characters |
| Messages sent per server | 600 + 240 x players in that server, per minute |
| Subscriptions per server | 20 + 8 x players in that server |
| Subscribe requests per server | 240 per minute |
| Messages received, whole experience | 400 + 200 x servers, per minute (Open Cloud guide; shared with the engine API) |
| Delivery | Best effort, not guaranteed |

Budget for shared topics: if S servers each publish once per minute to a topic every server subscribes to, the experience receives S x S messages per minute against a limit that grows only with S. Fan-in (many servers to one coordinator) and rare broadcasts scale; many-to-many chatter does not. Per-player topics (`"player-" .. userId`) burn the subscription budget: prefer one shared topic carrying user ids.

## MemoryStore

| Limit | Value |
|---|---|
| Memory quota | 64 KB + 1.2 KB x users, per experience (drops slowly after players leave) |
| Request units | 1000 + 120 x concurrent users, per minute, per experience |
| Item value size | 32 KB |
| Sorted map or queue | 1,000,000 items, 100 MB, one partition |
| Per partition (estimate) | About 30,000 RU per minute |
| Hash map per key (estimate) | About 5,000 write RU and 15,000 read RU per minute |
| Expiration | Up to 45 days (3,888,000 s); default 45 days for queue adds and sorted map sets |

RU costs: most calls 1 RU; `GetRangeAsync` and queue `ReadAsync` 1 RU per item returned (plus waiting time for reads); hash map `UpdateAsync` at least 2 RU. When memory is full, writes that grow memory fail (`TotalMemoryOverLimit`) while removals still work, which is why every write needs an expiration.

A hot single sorted map or queue hits the per-partition limit first: shard by user id modulo N across several maps.

## Teleports

Teleports can fail (`TeleportInitFailed`) for transient reasons (`Flooded`, `Failure`) and permanent ones; retry only the transient ones with backoff. Players arrive with whatever their last save was, so save and release the session lock before they leave.
