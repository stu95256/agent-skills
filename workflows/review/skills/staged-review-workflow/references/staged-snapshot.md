# Staged snapshot capture

Use [capture](capture.md) with `staged`. Use the returned snapshot descriptor, identities and state throughout the run. An empty snapshot has nothing to review.

Review only the captured staged contribution. Retain complete base/new blobs in the snapshot. Supply assigned diff hunks and sufficient pinned context to reviewers. Select additional package/lock/config/caller context from the captured `base_entries` and `new_entries` blob identities. Current worktree content and a later live cached diff cannot establish this snapshot's truth.

For Quick run the recheck directly. For Light or Deep finalize through [automation](automation.md) and use its returned verdict/report. If staged identity has changed, start a fresh capture without mixing run outputs. Worktree-only changes do not invalidate staged scope.
