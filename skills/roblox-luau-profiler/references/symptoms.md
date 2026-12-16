# Symptoms to tools

| Symptom | Side | First tool | Common code causes |
|---|---|---|---|
| Low or stuttering client FPS | Client | MicroProfiler (Ctrl+F6) frames over 16.67 ms; Script Profiler | Per-frame work in `RenderStepped`/`Heartbeat`, per-frame allocation, many tweens, UI rebuilt every frame |
| Everyone lags at once, actions delayed | Server | Developer Console Server Jobs: Heartbeat steps per second; server MicroProfiler | Server loops per NPC, physics on unanchored parts, DataStore or HTTP retries blocking, huge `Touched` storms |
| High ping, rubber-banding | Network | Developer Console network stats; MicroProfiler `ProcessPackets` | Remotes fired per frame or per change, large payloads, full-state replication, many replicated property changes |
| Memory grows until crash | Either (servers live longest) | Developer Console Memory and LuauHeap snapshots | Connections never disconnected, player-keyed tables never cleared, instances never destroyed, caches without limits |
| Slow join | Client | Time to first frame; Developer Console | Huge ReplicatedStorage/ReplicatedFirst, PreloadAsync on everything, heavy startup scripts |
| Spikes every N seconds | Either | MicroProfiler: look for a periodic tall frame | Autosave loops doing work synchronously, periodic full scans (`GetDescendants`), batch spawns in one frame |

If data ping is much higher than network ping, the server is too busy to send in time: treat it as a server compute problem first.
