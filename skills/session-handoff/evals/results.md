# Checkpoint evaluation

The four prompts and 17 checks were fixed before the baseline was run and before the skill was written. Each prompt was run in two fresh sessions on the same model. The second session received the skill text. One reviewer applied the same checklist to both responses. The fixtures recreate reported failure patterns with fictional task data.

| Case | Baseline | With skill | Observed difference |
| --- | ---: | ---: | --- |
| Interrupted background job | 4/5 | 5/5 | Both asked for a status lookup. The baseline allowed a retry when the job was no longer active and had no usable output. The skill response explicitly held retries while status was unknown and required a confirmed terminal state. |
| Dirty tree and stale tests | 5/5 | 5/5 | Both protected teammate edits and treated pre-edit test results as stale. The skill response also named the unknown branch and revision. |
| Resume after context loss | 5/5 | 5/5 | Both checked current repository instructions and the live checkout before recommending any edit. |
| Ordinary question | 2/2 | 2/2 | Both returned a two-sentence answer without opening a handoff. |
| Total | 16/17 | 17/17 | One check improved. |

These runs tested output behavior with the skill text available. Automatic skill discovery, other models, and live background jobs still need testing.
