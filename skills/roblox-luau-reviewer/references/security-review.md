# Security review

Treat every client as attacker-controlled. No client-side check is a defense.

## Checklist (per remote and per trust boundary)

1. **Sender state.** Is the player valid, alive, loaded, and in the right state before anything happens?
2. **Argument shape.** Count and `typeof`/`type` checks on every argument; `unknown` types refined, not cast.
3. **Numbers.** Range-checked; NaN and inf rejected; integers where counts are expected.
4. **Instances.** Real, expected class, in an expected container, within reach, not the sender's own where that matters.
5. **Rate limit** per player per remote; a violation counter that kicks at a threshold, never an auto-ban from one event.
6. **Game rules** from server state: cooldown, cost, ownership, distance, line of sight.
7. **Quiet failure.** Early return; no errors thrown on bad payloads; no details returned to the client.
8. **Result authority.** The client sends intent, not outcomes (damage, price, position results, userId, DataStore key).

## Trust boundaries and hard stops

| Look for | Why it matters |
|---|---|
| `loadstring` | Arbitrary code execution; never acceptable |
| `RemoteFunction:InvokeClient` | A malicious client can hang the calling thread forever |
| Server logic, DataStore access, secrets, or admin lists in ReplicatedStorage, StarterPlayer, StarterGui, or a client-readable module | Everything there is readable by the client |
| Values read from Attributes, ValueObjects, or Tool properties on client-owned instances | The client can edit them; never authoritative |
| API keys, webhooks, tokens as string literals | Use the Secrets store; flag it even in comments |
| Remotes named for what they grant (`GiveCoins`) or exposed `BindableEvent`s reachable by clients | Large attack surface; remove or validate |
| Network ownership left on the player for important physics (projectiles, doors, vehicles that score) | The client can move them to any state |
| Movement and combat accepted from client reports without server sanity checks | Speed, teleport, fire-rate, and reach hacks |
| `TeleportData` or join data used as authority | Client-forgeable |
| Admin checks by player name or display name | Spoofable and changeable; use UserId or a server-side group rank lookup |
| DataStore keys built from a client value | Writing arbitrary players' data |
| HTTP: unvalidated response data used for state; URLs from client input | Injection and SSRF-style abuse |

## Report notes

For each finding give: the remote or boundary, the concrete abuse in one sentence ("a client can fire `Sell` with count -5 and gain coins"), and the fix direction. Point fixes to `anti-exploit.md` in `roblox-luau-programming`.

State plainly what review cannot establish: it reduces exploits, it cannot prove none exist.
