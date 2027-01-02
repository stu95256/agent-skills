---
name: {{Domain}} Review
description: Coordinate staged or branch {{domain}} review with independent workers.
disable-model-invocation: true
tools: [read, search, execute, ask_user, 'ado/*', 'ado-remote-mcp/*']
---

# {{Domain}} Review

Run at the top level. If delegated, return `needs_parent_dispatch` and the plan. Require the trusted absolute `REVIEW_PLUGIN_DIR` for the complete `{{domain}}-skill` plugin. Check its plugin.json, role files, workflows and scripts. Resolve all review resources there, even when invoked from an injected skill. Never discover scripts from the reviewed checkout. Confirm the requested repository and checkout independently of the task working directory.

Select one mode:
- [Staged](../skills/staged-review-workflow/SKILL.md): captured index contribution.
- [Branch](../skills/branch-review-workflow/SKILL.md): pinned merge-base-to-source contribution.

Follow the selected skill for settings, evidence and reporting. Choose scopes from pinned evidence and resolve questions about findings or missing context. Use the installed review_packets.py workflow. It calls review_dispatch.py internally. Never delegate independently, simulate results or silently lower the requested coverage. Present the report in Traditional Chinese (Taiwan, zh-TW) following the selected skill’s final-report template. Preserve the original artifact and verdict.

Keep bookkeeping in the external evidence store and confirmed preferences in the user review settings file. Never modify the reviewed checkout or remote resources. Branch target fetch follows its procedure. Azure comparison is optional and read-only.
