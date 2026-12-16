# Deprecated API review

Every deprecated or superseded API in reviewed code is a finding (ID `DEP-n`). Fix directions must name the current replacement from this table, never another deprecated API. When unsure whether an API is still current, check the Creator Docs API reference before reporting it either way.

| Deprecated | Severity | Why it matters | Current replacement |
|---|---|---|---|
| `wait()` | Medium | Throttled, minimum ~1/30 s, unpredictable resume | `task.wait()` |
| `spawn()` | Medium | Delayed and throttled start | `task.spawn()` or `task.defer()` |
| `delay()` | Medium | Same scheduler problems | `task.delay()` |
| `tick()` | Low | Time zone dependent, imprecise | `os.clock()` (intervals), `os.time()` / `DateTime.now()`, `workspace:GetServerTimeNow()` |
| `Instance.new(class, parent)` | Low | Parent set before properties: extra replication and change events | Set properties, then `Parent` last |
| `BodyVelocity`, `BodyPosition`, `BodyGyro`, `BodyForce`, `BodyThrust`, `BodyAngularVelocity` | Medium | Legacy body movers | `LinearVelocity`, `AlignPosition`, `AlignOrientation`, `VectorForce`, `AngularVelocity` |
| `part.Velocity`, `part.RotVelocity` | Low | Superseded properties | `AssemblyLinearVelocity`, `AssemblyAngularVelocity` |
| `FindPartOnRay*` | Medium | Legacy raycast API | `workspace:Raycast(origin, direction, params)` |
| `Region3` part queries (`FindPartsInRegion3*`) | Medium | Legacy spatial query | `GetPartBoundsInBox`, `GetPartBoundsInRadius`, `GetPartsInPart` |
| `Humanoid:LoadAnimation` | Low | Deprecated on Humanoid | `Animator:LoadAnimation` |
| `Player:GetMouse()` | Low | Legacy input | Input Action System (`InputContext`, `InputAction`); `UserInputService:GetMouseLocation()` for aim |
| `ContextActionService:BindAction` | Low | Being sunset by Roblox | Input Action System |
| Motor6D `C0`/`C1` writes on R15 rigs | Medium | Error after the Avatar Joint Upgrade (all R15, February 18, 2027) | `AnimationConstraint.Transform`, `IKControl`; find joints by class |
| `:connect()` lowercase, `:disconnect()` | Low | Deprecated aliases | `:Connect()`, `:Disconnect()` |
| `Instance:Remove()` | Low | Leaves connections alive | `Instance:Destroy()` |
| `game.Workspace` | Low | Style; works | `workspace` |
| `unpack`, `table.getn` | Low | Legacy globals | `table.unpack`, `#t` |
| `ReserveServerAsync`, `ReservedServerAccessCode`, `ShouldReserveServer` | Low | Deprecated reserved-server flow | `TeleportOptions.ReservedServerId` with a stored GUID |
| `TeleportPartyAsync` | Low | Deprecated | One `TeleportAsync` call listing every party member |
| `collectgarbage` | Low | Deprecated in Roblox's type definitions | `gcinfo()` for heap size in KB |
| `getfenv`, `setfenv` | Medium | Deoptimize the whole module | Restructure |
| `loadstring` | Critical (security) | Arbitrary code execution | Remove |
| `PhysicsService:SetPartCollisionGroup`, `CreateCollisionGroup` | Low | Deprecated | `part.CollisionGroup`, `RegisterCollisionGroup` |
| Legacy Chat service APIs | Low | Superseded | `TextChatService` |
| `RenderStepped` for non-camera work | Low | Runs before render on the client, delays frames | `BindToRenderStep` for camera/character visuals, `Heartbeat` otherwise |

Group all occurrences of one API into one finding with every line listed. Deprecated APIs rarely outrank a dupe or security finding; order them by their severity column.
