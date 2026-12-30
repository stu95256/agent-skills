# Branch reviewer scope adapter

Coordinator only. Populate the [primary packet](../../staged-review-workflow/templates/subagent-prompt.md); append this expanded mode scope, not a path-only assignment:

```text
Mode: branch. Use refs, git_identities and the blob map in files.
Review only supplied merge-base-to-source hunks. Read additional context from
pinned commits; pre-change/deleted content comes from merge base. Target-only
changes are integration context: a finding needs an interaction introduced or
worsened by this contribution. Index/worktree/untracked content is excluded.
Later ref movement never changes this assignment.
```
