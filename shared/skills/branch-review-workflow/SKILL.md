---
name: branch-review-workflow
description: Explicit-only branch review.
license: MIT
---

# Branch Review Workflow

Review a committed contribution before merge. Source defaults to the current branch; target defaults to `master`. Use [staged mode](../staged-review-workflow/SKILL.md) for index changes. Do not create a PR, merge or implement fixes.

Run **{{Domain}} Review** as the top-level coordinator, or use a compatible top-level host with installed named workers and Review Dispatcher Extension. Missing required dispatch/worker capability means `Incomplete`.

## Prepare

Read the [shared contract](../staged-review-workflow/references/review-contract.md), [runtime](../staged-review-workflow/references/runtime-and-evidence.md) and [branch procedure](references/BRANCH_REVIEW_WORKFLOW.md) once.

1. Run `review_snapshot.py branch` using [the automation contract](../staged-review-workflow/references/automation.md) and branch procedure. It resolves refs, optionally fetches an explicitly selected remote target, pins the three SHAs and captures changed blobs. Contribution is exclusively merge-base-to-source; target-only changes are integration context.
2. Batch independent captures and reuse frozen bytes. Exclude index/worktree/untracked content. Acquire changed files, relevant package/config/caller context and only risk-required dependency source.
3. Select the [baseline Skill](../code-review-and-quality/SKILL.md) and evidenced specialists using [Skill routing](references/skill-routing.md). Record all [required coverage and known gaps](../staged-review-workflow/references/automation.md#finalization-plan) before dispatch. Prepare [seat packets](templates/subagent-prompt.md) with two independent seats per required cell; keep cells even if no seats can be dispatched.

## Review and finalize

Submit primary work through the [Extension batch tool](../staged-review-workflow/references/batch-dispatch.md). Run mechanical preflight, aggregate candidates, then `review_finalize.py prepare` to freeze coverage inputs and claim bundles. Submit semantic coverage/claim validation together using [validator packets](../staged-review-workflow/templates/validator-prompt.md). After all required and auxiliary outcomes settle, `review_finalize.py finalize` checks evidence, quorum, mappings and decisions, determines the verdict and renders the Chinese report. Never dispatch a final-manifest or formatter agent.

Return [the generated Chinese report](templates/final-report.md) without substantive rewriting. Later ref movement does not invalidate pinned objects; the program checks object availability without refreshing refs.

Never edit the reviewed checkout, stage, commit, push, checkout, merge, rebase, reset or run mutating checks. Coordinator writes are limited to the external evidence store; only the procedure's explicit target fetch may update Git metadata.
