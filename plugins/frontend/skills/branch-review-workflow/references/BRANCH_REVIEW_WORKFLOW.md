# Branch scope

Default to the current named branch (detached HEAD needs an explicit source) and `master` unless the user names a target. Pass explicit commits or tags unchanged. Never guess a remote or silently change targets.

For a named shared target with known remote and permitted network access, pass the remote through `--fetch-remote` and its branch through `--target`. Respect fetch opt-outs. This target fetch is the sole Git write exception. Without fetch, report unverified freshness unless deliberately pinned.

Use [capture](../../staged-review-workflow/references/capture.md). Read only the pinned merge-base-to-source diff and corresponding callers/contracts. Index, worktree and untracked changes are excluded. An empty endpoint diff with source commits warrants inspecting the captured commit log before describing the result. Integration findings require an interaction introduced or worsened by the contribution. Inspect pinned target context when needed. Never merge or create a worktree. Report integration limits.

For all numeric review counts include the [branch adapter](../templates/subagent-prompt.md) in every primary packet. Recheck pinned object availability, never current ref positions.
