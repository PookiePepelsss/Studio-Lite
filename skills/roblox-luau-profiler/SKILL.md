---
name: roblox-luau-profiler
description: Investigate Roblox performance problems at runtime - lag, low FPS, server heartbeat drops, high ping, memory leaks, long load times - by reproducing the problem, measuring with the MicroProfiler, Script Profiler, Developer Console (Memory, LuauHeap, Server Stats, network), and code probes, finding the real hot path, and handing a measured fix plan to roblox-luau-programming. Use whenever the user says their game is laggy, stutters, has frame drops, high ping, rising memory, crashes after hours, slow joins, or asks how to profile or read the MicroProfiler. Measures and diagnoses; static review goes to roblox-luau-reviewer.
---

# Roblox Luau Profiler

Measure before changing anything. This skill turns "my game is laggy" into a named cost with a number, a cause in the code, and a fix that is measured again afterwards. It does not guess from code alone; that is the reviewer's job.

## Workflow

1. **Classify the symptom** (`references/symptoms.md`): client FPS, server heartbeat, network (ping, data ping), memory growth, or load time. Each has a different first tool.
2. **Reproduce** with the smallest scenario that shows it: player count, location, action, time played. Record the baseline number (FPS, heartbeat steps/sec, ping, LuaHeap MB, join seconds). For FPS and stutter use `assets/FrameStats.luau`: it reports the 1% low, p95 and p99 frame time, and hitch count, because an average of 58 fps can still stutter badly.
3. **Measure the right side.** Client symptoms on the client; server symptoms on the server (Developer Console Server tabs, server MicroProfiler). Studio is not a live server: confirm important findings in a live test server.
4. **Find the hot path** (`references/tools.md`): MicroProfiler frames over budget, Script Profiler top functions, LuauHeap snapshots for leaks, network stats for traffic. Add `assets/Probe.luau` tags around suspects.
5. **Explain the cause** in one sentence with the evidence ("Heartbeat spends 6 ms in `EnemyAI.update`, 4 ms of it in `GetPartBoundsInRadius` per enemy").
6. **Hand off** the fix to `roblox-luau-programming` with the measurement to beat, then re-measure the same scenario. Report before and after.

## Budgets

| Target | Budget |
|---|---|
| Client frame at 60 FPS | 16.67 ms total; your scripts a small part of it |
| Server heartbeat | Close to 60 steps per second; sustained drops mean server compute is over budget |
| Server memory | Stay well below the documented ceiling (the docs suggest under 50% of server memory) |
| LuaHeap / InstanceCount | Flat over time at steady player count; steady growth means a leak |

Verify these against the current Creator Docs ("Identify performance issues") when exact numbers matter.

## Rules

- One change at a time, re-measured in the same scenario.
- Report numbers with where they came from (Studio, live server, client device). Never invent a measurement.
- Probes and `debug.profilebegin` tags in hot paths are for investigation; remove or gate them afterwards.
- Prefer the biggest measured cost first; do not micro-optimize code that the profile does not show.
- When the cause is art, physics, or rendering (meshes, textures, collisions), say so and stop: this skill covers code and data.

## References

| Need | Read |
|---|---|
| Symptom to first tool, and common causes | `references/symptoms.md` |
| MicroProfiler, Script Profiler, Developer Console, network tools | `references/tools.md` |
| Leak hunting step by step | `references/leaks.md` |
| Report format and handoff | `references/report-template.md` |

Assets: `assets/Census.luau` (counts instances by class and place, twice, and lists what grew: names the leak), `assets/FrameStats.luau` (frame-time percentiles and hitches for before/after runs), `assets/Probe.luau` (timing scopes, remote traffic counter, memory trend sampler).
