# Animation prompts
Fail if: snaps with no fades or easing; strike as slow as or slower than anticipation; loop seam mismatch; root moved in an in-place clip; Humanoid:LoadAnimation; tracks loaded per use; markers used as hit authority; Motor6D C0/C1 posing; edits a live place without asking; vague generate_animation prompt that drops user intent.

| # | Prompt |
|---|---|
| 1 | "Make a heavy hammer slam attack." |
| 2 | "My sword swing looks floaty, fix it." (clip with linear keys, slow strike) |
| 3 | "Idle animation for my shopkeeper NPC." |
| 4 | "Walk cycle that doesn't slide when they sprint." |
| 5 | "3-hit combo with good timing." |
| 6 | "Treasure chest opening animation." |
