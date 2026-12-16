# Prediction with server authority

Goal: actions feel instant on the client while the server remains the only source of truth.

## Pattern

1. Client assigns a sequence number, plays a cosmetic result immediately (animation, sound, muzzle flash, local cooldown UI), and fires intent with the sequence number.
2. Server validates and decides (hit, damage, cost), then replies with the sequence number and the authoritative outcome.
3. Client confirms or corrects: keep the effect if accepted, roll back the cosmetic (refund cooldown UI, remove a predicted projectile) if rejected.

Predict visuals only. Never predict currency, inventory, damage numbers that matter, or anything another player sees as truth.

## Hit registration

- The client may suggest a target; the server checks distance, line of sight, cooldown, and weapon state from its own positions.
- Allow a latency tolerance (extra reach of a few studs) rather than rewinding the world; rewinding (lag compensation) needs stored position history per entity and is easy to abuse. If you add it, cap the rewind window and use server-recorded history only.

## Movement

With Server Authority enabled (`Workspace.AuthorityMode = Server`), the engine predicts and reconciles default character movement for you; check its current docs and prefer it for new games. Without it, Roblox replicates character movement from the owning client. Keep server-side sanity checks (speed, teleport distance) from `roblox-luau-programming` `anti-exploit.md`, and own physics on the server for anything that scores.

## Reconciliation of predicted state

Keep a list of unconfirmed actions by sequence number. On each server reply, drop confirmed ones and replay the rest on top of the authoritative state. Bound the list (for example 64 entries) and resync from a full snapshot if it overflows.
