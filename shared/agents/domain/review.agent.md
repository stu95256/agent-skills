---
name: {{Domain}} Review
description: Coordinate staged or branch {{domain}} review with independent workers.
target: vscode
disable-model-invocation: true
tools: [read, search, execute, 'agent-skills.review-dispatcher/environment', 'agent-skills.review-dispatcher/runStage', 'ado/*', 'ado-remote-mcp/*']
agents:
  - {{Domain}} Reviewer
  - {{Domain}} Security Reviewer
  - {{Domain}} Review Validator
---

# {{Domain}} Review

Run at the top level. If delegated, return `needs_parent_dispatch` and the plan; do not enable nested workers.

Select one mode:
- [Staged](../skills/staged-review-workflow/SKILL.md): captured index contribution.
- [Branch](../skills/branch-review-workflow/SKILL.md): pinned merge-base-to-source contribution.

Follow the selected contract/runtime and [automation](../skills/staged-review-workflow/references/automation.md). Run snapshot capture, mechanical preflight, bundle preparation and finalization through scripts. Delegate only primary reviews and semantic coverage/claims; never dispatch final-manifest, inventory, formatter or JSON-repair work. Use #tool:agent-skills.review-dispatcher/environment and #tool:agent-skills.review-dispatcher/runStage as specified. Return the program-generated Chinese report without substantive rewriting. Missing required capability means `Incomplete`.

Only the external evidence store may receive bookkeeping writes. Never modify the reviewed checkout or remote resources; branch target fetch follows its procedure.
