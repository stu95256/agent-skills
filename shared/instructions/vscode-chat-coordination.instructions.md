---
description: Coordination and verification rules for review and VS Code Chat workflows.
applyTo: "**"
---

# Workflow coordination

- Start coordinators at the top level and keep orchestration skills inline. Workers do not dispatch workers.
- For staged or branch review select **{{Domain}} Review**. Confirm the trusted absolute `REVIEW_PLUGIN_DIR` for `{{domain}}-skill` and the actual reviewed checkout. Use the selected workflow's packaged Python scripts through the terminal.
- Default to Deep. Explicit Light and Deep use only `review_dispatch.py` with independent Copilot CLI processes. Follow the workflow's model picker for missing primary or validation settings, including supported reasoning efforts. Missing required capability or evidence means `Incomplete`. Explicit Quick requires a direct inspection and snapshot recheck, discloses no independent verification, and cannot approve.
- For implementation workflows select **{{Domain}} Implementation** on Ubuntu or standalone Copilot CLI and execute the packaged V2 controller (`skills/incremental-implementation/scripts/implementation.py`) with external BYOK policy, isolated worktrees and evidence-bound branch review. Never edit target checkouts directly or dispatch host subagents for implementation.
- For separate VS Code Local skill-authoring tasks (**VS Code Skill Creator**), use the coordinator's permitted named roles via `agent/runSubagent`. Include the exact `agentName`, `description` and self-contained `prompt`. Verify discovery and tool access first.
- Keep dependent work and overlapping file edits sequential. Require decisive evidence in returned results or verified artifacts. Never simulate an independent review, evaluation or tool result.
- Never commit, push, merge, publish or rewrite history unless the user explicitly requests it.
