---
name: studio-lite
description: Use when working in Roblox Studio through the studio-lite tools (run, read, test, compare, call...), before the first call of a session, or when Studio work takes many calls, long Luau scripts, big answers or too many tokens. Covers finding and editing code, play tests, testing items, new models, asset swaps and pictures.
---

# Studio Lite

One job, one call. Find the job below and send that call as written; these arguments are complete, so `schema` is not needed for them.

## Job to call

| Job | Call |
|---|---|
| Find code by topic | `read {"items":["?water crop"]}` |
| Read known functions | `read {"items":["ShopService.buy","ShopService.sell","ShopClient.open"]}` (all of them in one call) |
| Change code | `run`: `return edit("ShopService",{{"cost = 1","cost = 2"}})`. It checks the script itself |
| Values from many objects | one `run` that loops and returns one line each |
| Prove a change in Play | `test {"save":"Shop","server":"...return result","errors_only":true}`. Starts, runs, stops, cleans up |
| Items work for a player | `call {"name":"item","arguments":{"items":["chairOak","tableOak"]}}`. Places, sits, holds, breaks, errors, one picture. Up to 8 items |
| Show a new mesh file, no upload | `call {"name":"model","arguments":{"action":"preview","file":F,"target":"RS.Blocks.lamp"}}` |
| Put it in the game (after the user's yes) | `steps {"steps":[{"tool":"model","action":"upload","file":F},{"tool":"model","action":"swap","file":F,"into":["RS.Blocks.lamp","RS.Tools.lamp"]},{"tool":"item","items":["lamp"]}]}` |
| Where is an asset used | `call {"name":"uses","arguments":{"id":"123"}}` (objects and scripts) |
| Replace it everywhere | `call {"name":"swap","arguments":{"old":"123","new":"456"}}` (objects and scripts, undoable) |
| Look at things | `compare {"items":[...]}` or `compare {"pairs":[[old,new]]}`; `shot {"around":path}` |
| Mouse and keys in Play | `press {"do":["click Buy","key E"]}` |
| Undo an edit | `call {"name":"undo"}` |

## Writing the call

- **Several calls you already know:** one `steps`. Its steps take every tool above by name, `item`, `model`, `uses` and `swap` too, arguments beside `tool`.
- **Luau in `run`:** use the helpers `path grep edit tree parts bounds count each RS SS SSS f`. Return a short text: `local o={} ... o[#o+1]=f("%s %d",n,c) ... return table.concat(o,"\n")`.
- **Game modules in Play:** `test` server and client code runs inside the game, so `mod(SSS.Services.ShopService)` is the live module and `me` is the player.
- **A script failed or needs one change:** `run {"fix":[["old text","new text"]]}` (or `test {"fix":...}`) runs the last one again with only that changed. Never send the whole script twice.
- **The same Luau a second time:** `save_as` once, then `use`.
- **An answer names what it did.** `swap`, `edit`, `item` and `model` report every change and problem; that report is the check.

## Example

"Selling should pay 5, not 3. Prove it."

```
read {"items":["?sell price"]}
steps {"steps":[
 {"tool":"run","code":"return edit(\"ShopService\",{{\"price = 3\",\"price = 5\"}})"},
 {"tool":"test","save":"Sell","errors_only":true,"server":"local S=mod(SSS.Services.ShopService) S.give(me,\"apple\",1) local a=S.coins(me) S.sell(me,\"apple\",1) return S.coins(me)-a"}]}
```

Two calls: found, changed, checked, proven on a throwaway save.
