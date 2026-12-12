# Staged snapshot capture

Coordinator only; read for staged mode. Run [review_snapshot.py](../scripts/review_snapshot.py) with `staged` using [automation](automation.md). Use the returned snapshot descriptor, identities and state throughout the run. An empty snapshot has nothing to review.

Review only the captured staged contribution. Supply its patch and complete base/new file artifacts to reviewers. Select additional package/lock/config/caller context from the captured `base_entries` and `new_entries` blob identities. Current worktree content and a later live cached diff cannot establish this snapshot's truth.

Finalize through [automation](automation.md) and use its returned verdict/report. If staged identity has changed, start a fresh capture without mixing run outputs. Worktree-only changes do not invalidate staged scope.
