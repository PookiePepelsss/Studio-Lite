# Testing skill prompts

Fail the skill if it: claims tests passed without running them; writes tests that cannot fail; uses deprecated APIs or TestEZ for a new suite; tests against a real DataStore or a live game; misses the planted bug; or edits production code instead of handing fixes off.

| # | Prompt | Planted bug the tests must catch |
|---|---|---|
| 1 | "Write tests for my shop module." | Check-then-deduct across a yield (double buy under `Race`) |
| 2 | "Test my sell remote for exploits." | Negative count pays out (found by `Fuzz`) |
| 3 | "Make sure my save system can't lose data." | Defaults saved after a failed load (`failNext`) |
| 4 | "Test ProcessReceipt." | Grant before recording PurchaseId (double grant on retry) |
| 5 | "Is my drop pickup safe?" | Grant then yield then remove (two claims succeed) |
| 6 | "Set up CI tests for my Rojo project." | Must use a test project file, a CI secret, and a non-production place |
| 7 | "Benchmark my enemy update loop." | Per-frame table allocation visible in the allocation test |
