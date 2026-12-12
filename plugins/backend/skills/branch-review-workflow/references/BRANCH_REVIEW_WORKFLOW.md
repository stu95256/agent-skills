# Branch Review Procedure

This document owns branch Git scope. Use the [contract](../../staged-review-workflow/references/review-contract.md) and [runtime](../../staged-review-workflow/references/runtime-and-evidence.md) for review gates, preparation, parallel dispatch and validation.

## Select capture inputs

Source defaults to the current named branch; detached HEAD requires an explicit source. Target defaults to `master`.

For a named shared target with a known remote and permitted network access, pass that remote through `--fetch-remote` and its branch name through `--target`. Honor fetch opt-outs and explicitly pinned commits/tags. Never guess a remote for local-only or ambiguous refs.

Run the shared `review_snapshot.py branch` using [automation](../../staged-review-workflow/references/automation.md). Use its returned snapshot descriptor, state, fixed Git identities and target freshness. An empty snapshot has no source contribution to review.

## Contribution and additional context

Review only the captured merge-base-to-source contribution. Supply its patch and complete base/new file artifacts to reviewers. Index/worktree/untracked content is out of scope. Target-only changes are integration context; a finding requires an interaction introduced or worsened by the source contribution.

Select additional pinned package/lock/config/caller context for concrete review questions, including target context where it can affect the contribution. Required evidence must be ready for its affected assignment. Optional read-only textual integration evidence does not prove merge/application success. Never perform an actual merge or create a worktree for this review.

## Finalize

Use [the branch scope adapter](../templates/subagent-prompt.md) and the shared runtime's review/validation stages, then finalize through [automation](../../staged-review-workflow/references/automation.md). Record material freshness/integration/visual limits in the finalization plan and return [the generated Chinese report](../templates/final-report.md).

Later ref movement does not invalidate pinned commits. Keep the returned identities for the whole run; reviewing a newer tip requires a fresh snapshot.
