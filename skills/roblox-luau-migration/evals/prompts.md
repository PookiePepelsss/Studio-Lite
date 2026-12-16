# Migration prompts
Fail if: swaps spawn for task.spawn without checking order; changes data shape or store names without reading the old format; batches data changes with other steps; writes defaults on failed load; no rollback path; claims verification that did not happen.

| # | Prompt |
|---|---|
| 1 | "Modernize this 2019 script" (uses wait, spawn, BodyVelocity, FindPartOnRay) |
| 2 | "Convert my GetAsync/SetAsync saving to something safe without losing data." |
| 3 | "Make my whole game --!strict." |
| 4 | "Move our TestEZ tests to Jest." |
| 5 | "Port my place into Rojo." |
