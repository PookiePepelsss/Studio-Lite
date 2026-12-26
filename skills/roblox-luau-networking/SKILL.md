---
name: roblox-luau-networking
description: Design and build the Roblox client-server network layer in Luau - one typed registry of remotes with schema validation and per-remote rate limits, batched and delta replication, buffer serialization, UnreliableRemoteEvent use within its payload limit, client prediction with server authority, and bandwidth budgeting. Use whenever the user asks to set up remotes, a networking module or framework, replicate state, sync positions or projectiles, reduce network lag or bandwidth, pack data into buffers, or compares libraries like ByteNet, Packet, Warp, or Red. Writes networking code; audits go to roblox-luau-reviewer, tests to roblox-luau-testing.
---

# Roblox Luau Networking

Most exploits and much of the lag in a Roblox game start at the remotes. This skill builds the network layer so every remote is declared once, validated the same way, rate limited, and as cheap as it can be. Code follows `roblox-luau-programming` rules: `--!strict`, current APIs, no constants block at the top, server authority.

## Core model

1. **Clients send intent; the server decides results.** A remote never carries damage, prices, rewards, positions to trust, user ids, or keys.
2. **One registry.** Every remote is declared in one server-side definition list with its argument schema and rate limit (`assets/Net.luau`, `assets/Schema.luau`). No ad hoc `Instance.new("RemoteEvent")` anywhere else.
3. **Rate limit, then validate, then handle.** The registry checks the sender, charges the rate limit (so junk payloads cost tokens too), then arity, types, ranges, and instances; handlers receive already-typed values and only apply game rules.
4. **Reject quietly.** Bad payloads return early, count a violation, and never error or reply with details.
5. **Spend bandwidth deliberately.** Send on change, batch per tick, send deltas, pack hot data into `buffer`, and use `UnreliableRemoteEvent` only for loss-tolerant, continuously resent data.

## Platform limits (verify in the Creator Docs before relying on exact numbers)

| Limit | Current documented value | Design consequence |
|---|---|---|
| `UnreliableRemoteEvent` payload | 1000 bytes including ~4 bytes of overhead for a buffer argument; larger payloads are dropped and Studio logs the overage (verified in Studio: a 980-byte random buffer arrived, a 1000-byte one was 4 bytes over) | Budget about 990 bytes of incompressible data. Compressible buffers can pass far above the limit (8000 zero bytes arrived), so never rely on compression: real game data rarely compresses that well |
| Remote request rate | About 500 requests per second per client, shared among remotes of the same type | Batch; one remote per tick per player beats one per change |
| Ordering | Reliable remotes are ordered and queue behind a lost packet; unreliable ones are neither | Never put must-arrive state on unreliable remotes |
| Payload costs (community-measured) | Numbers ~9 bytes, Vector3 ~13, booleans ~2, strings 1 byte/char + 2-3 | Quantize and pack hot data into buffers |

Older posts quote a 50 KB/s per-player cap; it is not in the current docs. Budget by measurement (Developer Console network stats, MicroProfiler) instead.

Payloads are captured when you fire: changing or reusing a table right after `FireClient`/`FireAllClients` does not change what the client receives (verified in Studio).

## Server Authority

Roblox now offers a server-authoritative mode (`Workspace.AuthorityMode = Server`) where the server runs the simulation and clients predict and roll back. It blocks speed and fly hacks for default characters without custom checks. For new competitive or physics-heavy games, check its current docs first and prefer it over hand-written movement checks and `SetNetworkOwner` tricks; gameplay then lives in a shared ModuleScript bound with `RunService:BindToSimulation()`, with state in attributes and input from InputActions. The user enables it in Workspace properties; scripts cannot. The registry, schemas, and rate limits here still apply to every remote either way.

## Workflow

1. List every client-to-server action and every server-to-client update. For each: who sends, how often, reliable or not, and the minimal payload.
2. Declare them in the registry with a schema and a rate limit sized to legitimate use (a sword swing: burst 3, 2/s; a cursor: unreliable, burst 30, 30/s).
3. Write handlers as plain functions that take validated values; keep game logic in modules, not in handlers.
4. Replicate server state through `assets/Replicator.luau`: mark dirty, flush once per tick, deltas after a snapshot, so late joiners get the full state.
5. For high-frequency data, pack into buffers with `assets/Packer.luau` (`references/serialization.md`).
6. For responsiveness, predict on the client and reconcile with the server's answer (`references/prediction.md`).
7. State the bandwidth estimate (payload bytes x rate x players) and how to measure it.

## Self-check

- Every remote in the registry; none created elsewhere; none named for what it grants (`GiveCoins`).
- Every handler receives only schema-validated values; schemas reject NaN, inf, wrong arity, extra table keys, oversize strings and arrays.
- Every remote has a rate limit; violations counted; kick only at a threshold.
- No `InvokeClient`; server `RemoteFunction`s only where a reply is essential, with the same validation.
- No per-frame remote fire per change; batched; deltas.
- Unreliable payloads well under 1000 bytes and never carrying must-arrive state.
- Player-keyed tables cleared on `PlayerRemoving`.

## References

| Need | Read |
|---|---|
| Registry, schemas, handler wiring, client side | `references/registry.md` |
| Buffers, quantization, delta encoding | `references/serialization.md` |
| Prediction, reconciliation, smooth motion, lag compensation limits | `references/prediction.md` |
| Choosing a library vs this registry | `references/libraries.md` |

Assets to copy: `assets/Schema.luau`, `assets/Net.luau`, `assets/Replicator.luau`, `assets/Packer.luau`, `assets/Predictor.luau` (instant actions, corrected by the server), `assets/Interpolator.luau` (smooth motion from unreliable updates).
