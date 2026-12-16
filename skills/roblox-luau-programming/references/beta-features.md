# Beta and recently released Luau features

**Last verified: 2026-12-10.** Re-check before relying on anything marked beta; these change without notice.

| Feature | Status as verified | Source |
|---|---|---|
| `if local` / `if const` | Studio beta announced 2026-10-06; **fully released 2026-12-02** (DevForum thread 4918297, retitled "[Full Release] Conditional Bindings: if local and while local"; works in live experiences and Studio) | DevForum, Luau RFC `syntax-if-local` |
| `while local` / `while const` | Added 2026-11-11 in the beta; **released with the 2026-12-02 full release**. Luau 0.746+ supports the statement form | DevForum, whatsnew.fyi Luau changelog |
| `export local/const/function` | Enabled temporarily around the v724 rollout, then **rolled back** (DevForum thread 4831433, 2026-08-26 and 2026-09-02). Staff gave no ETA and said the design may change. Current state per the brief: Studio beta "Luau Modularity" | DevForum, Luau RFC #179 |
| Cyclic requires | Same beta; every module in the cycle must use `export`. Luau RFC "Support Cyclic Imports" describes the design | rfcs.luau.org |

## Rule

If the user has not said the relevant beta is on, write the stable form and add one line, for example: "Uses a frozen-table return; with Luau Modularity enabled this becomes `export function` lines." Always name beta dependencies of the file you wrote.

## Re-verify

Search DevForum and the Creator Docs release notes for each feature, check the Luau RFC repo for semantic changes (export semantics were being redesigned), then update the table and the date above.
