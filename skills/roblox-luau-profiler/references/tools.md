# Tools

Verify menu names against current Studio; they move between releases.

## MicroProfiler
- Open with Ctrl+F6 (Ctrl+Alt+F6 on some layouts), or from the Developer Console for the server. Pause, then inspect tall frames.
- Read the frame graph against 16.67 ms. Click into a tall frame and follow the deepest wide bars.
- Your code appears under the scope that runs it (`RunService.Heartbeat`, `PreSimulation`, ...) and under your own `debug.profilebegin` labels (`Probe.scope`).
- Network: `ProcessPackets`, "Allocate Bandwidth and Run Senders". Physics: `physicsStepped`, `worldStep`. Humanoids: `stepHumanoid`. Rendering: `updateInvalidatedFastClusters` (investigate over a few ms).
- Dump a capture to share or compare before/after.

## Script Profiler
- In the Developer Console (and Studio), records which functions use the most time over a window. Start it, reproduce, stop, sort by total time. Best for "which script" before MicroProfiler detail.

## Developer Console (F9)
- **Memory:** usage per category (LuaHeap, Script, Instances, Physics, Graphics) for Client or Server; watch the trend over minutes.
- **LuauHeap:** snapshots of the Luau heap; take two at the same player count minutes apart and compare what grew.
- **Server Jobs:** Heartbeat steps per second.
- **Server Stats / Network:** ping, data ping, send and receive rates.
- **Log:** errors and warnings; a warning flood is itself a performance problem.

## Code probes (`assets/Probe.luau`)

```lua
--!strict
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Probe = require(script.Parent.Probe)
local EnemyAI = require(script.Parent.EnemyAI)

EnemyAI.update = Probe.scope("EnemyAI.update", EnemyAI.update)
Probe.countRemotes(ReplicatedStorage)
local stopMemory = Probe.trackMemory(5, 12) -- compares the lowest heap size of each minute
local stopReport = Probe.report(10)
-- when the investigation ends: stopMemory(); stopReport()
```

Gate probes behind a server-side flag; they cost time themselves. Remove them when done.

## Studio versus live
Studio runs server and client on one machine with no real network. Confirm network and memory findings on a live test server with real players or several test accounts, and say which environment each number came from.
