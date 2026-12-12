---
name: staged-review-workflow
description: Explicit-only staged review.
license: MIT
---

# Staged Review Workflow

Review only the captured staged contribution. Use [branch mode](../branch-review-workflow/SKILL.md) for committed changes. This workflow does not review its own documentation or implement fixes.

Run **{{Domain}} Review** as the top-level coordinator, or use a compatible top-level host with the installed named workers and Review Dispatcher Extension. Missing required dispatch/worker capability means `Incomplete`; coordinator analysis cannot replace independent seats.

## Prepare

Read the [shared contract](references/review-contract.md) and [runtime](references/runtime-and-evidence.md) once. They own review gates and orchestration; do not copy their full contents into every assignment.

1. Run `review_snapshot.py staged` using [the automation contract](references/automation.md) and [staged snapshot capture](references/staged-snapshot.md). The program freezes HEAD/unborn identity, index and patch, checks consistency and captures changed blobs. Empty staged contribution has nothing to review.
2. Select the [baseline Skill](../code-review-and-quality/SKILL.md) and evidenced specialists using [Skill routing](references/skill-routing.md). Capture shared context once from pinned base/index blobs, excluding unstaged/untracked content.
3. Record all [required coverage and known gaps](references/automation.md#finalization-plan) before dispatch. Freeze [seat packets](templates/subagent-prompt.md), with two independent seats per required cell. Keep required cells even when no seats can be dispatched.

## Review and finalize

Submit primary work through the [Extension batch tool](references/batch-dispatch.md). Run the mechanical preflight, aggregate candidates, then run `review_finalize.py prepare` to freeze coverage inputs and claim bundles. Submit semantic coverage/claim validation together using [validator packets](templates/validator-prompt.md). Run `review_finalize.py finalize` after all required results settle; it verifies identities, evidence, quorum, finding mappings and decisions, determines the verdict and renders the Chinese report. Never dispatch a final-manifest or formatter agent.

The finalizer rechecks HEAD/index immediately before publication. Changed identity means `Incomplete`; worktree-only changes do not invalidate the snapshot. Return [the generated Chinese report](templates/final-report.md) without substantive rewriting, retaining confirmed findings and material gaps even when incomplete.

Never modify the reviewed checkout or run mutating checks. Only the coordinator's separate temporary evidence store may receive review bookkeeping.
