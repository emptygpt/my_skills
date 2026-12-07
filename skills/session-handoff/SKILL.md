---
name: session-handoff
description: Write or resume a coding-task checkpoint when a session is interrupted, compacted, switched to another agent or developer, or moved to a fresh checkout. Use for handoffs, partial progress, and uncertain in-flight work. Ordinary explanations and summaries with no work to transfer are outside its scope.
---

# Session handoff

Use task notes and any available read-only evidence. A checkpoint should fit on one screen. Preserve the user's current goal and authorized scope. Keep paths relative to the repository. Use stable references such as a branch, revision, file, run ID, or exact check command. Omit sensitive values and unrelated personal details.

## Write a checkpoint

- **Goal and scope** — desired outcome and any explicit limits.
- **Snapshot and changes** — known branch and revision, this task's changes, and work owned by someone else. Mark missing details **Unknown** when they matter to resuming.
- **Verification** — distinguish **Confirmed**, **Stale**, and **Unknown**. Record the check, its observed result, and the revision or file state it covered when available. A test run before a relevant edit is **Stale**. A claim without a result is **Unknown**.
- **Pending operations** — if a background job or external action was started, record its reference and last observable state. A stopped chat, timeout, or missing output leaves the operation **Unknown**. Start with a read-only status or receipt lookup. Hold any retry while the outcome is unknown. Once a terminal outcome and the need for a retry are established, check that the retry is still authorized.
- **First action** — give one concrete next step and its target. Keep unresolved decisions or out-of-scope findings under **Follow-ups**.

## Resume from a checkpoint

1. Read the current instructions that apply to the target. Confirm the live branch, revision, and working-tree state against the snapshot before editing. The checkpoint records prior context and does not grant authorization.
2. Resolve any uncertain in-flight operation by checking its source of truth. If lookup is unavailable, record the gap and preserve the operation as **Unknown**.
3. Reconcile the handoff with current files and instructions. Protect others' edits. Run applicable checks against the current state and record what you observed. If you only have pasted notes, give the next session a verification plan and leave current results unknown.
