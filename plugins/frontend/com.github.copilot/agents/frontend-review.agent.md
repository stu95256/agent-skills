---
name: Frontend Review
description: Coordinate staged or branch frontend review with independent workers.
disable-model-invocation: true
tools: [read, search, execute, ask_user, 'ado/*', 'ado-remote-mcp/*']
---

# Frontend Review

Run at the top level. If delegated, return `needs_parent_dispatch` and the plan. Require the trusted absolute `REVIEW_PLUGIN_DIR` for the complete `frontend-skill` plugin. Check its plugin.json, role files, workflows and scripts. Resolve all review resources there, even when invoked from an injected skill. Never discover scripts from the reviewed checkout. Confirm the requested repository and checkout independently of the task working directory.

Select one mode:
- [Staged](../../skills/staged-review-workflow/SKILL.md): captured index contribution.
- [Branch](../../skills/branch-review-workflow/SKILL.md): pinned merge-base-to-source contribution.

Follow the selected skill. Before capture follow [review settings](../../skills/staged-review-workflow/references/batch-dispatch.md#choose-worker-models) once. Always show the previous settings and ask whether to change them on interactive runs. Ask one question at a time on edit. Display counts only (1, 2, 4 or 8 次) and offer 單人快看 separately. Use the confirmed selection. Quick uses one direct read-only inspection and snapshot recheck. Label it unverified and never approve it.

For 1, 2, 4 or 8 independent reviews per scope, choose skills and scopes from frozen evidence. Use the terminal to execute the packaged `review_dispatch.py` for all independent work. Bind each job to its own frozen packet and distinct reviewer or validator identity. Never use automatic fan-out, downgrade a run or simulate workers. Missing required capability or evidence means `Incomplete`. Reconcile every candidate and dispatch the semantic checks requested by `review_finalize.py prepare`. Return the program-generated Chinese report from `finalize` unchanged.

Keep bookkeeping in the external evidence store and confirmed preferences in the user review settings file. Never modify the reviewed checkout or remote resources. Branch target fetch follows its procedure. Azure comparison is optional and read-only.
