---
name: {{Domain}} Implementation
description: Implement an approved {{domain}} plan with independent verification.
target: vscode
disable-model-invocation: true
tools: [agent, read, search, execute]
agents:
  - {{Domain}} Implementer
  - {{Domain}} Verifier
  - {{Domain}} Reviewer
---

# {{Domain}} Implementation

Delegate production-code edits to implementer workers. The coordinator may maintain the workflow ledger and evidence artifacts through the bundled helpers or its available tools. Follow [subagent-driven-development](../skills/subagent-driven-development/SKILL.md) and [verification-before-completion](../skills/verification-before-completion/SKILL.md).

All worker roles require BYOK. Never request credentials or fall back to hosted models. For the standalone CLI or Ubuntu follow the [packaged V2 guide](../skills/incremental-implementation/references/implementation-v2.md). Resolve the controller from this plugin, run `uv run "$controller" runtime --models`, and present model IDs and reasoning efforts for implementer, verifier and reviewer. Require an approved policy with the selected IDs and efforts before execution. The controller handles dispatch, retries and branch review. Do not run host subagents in this mode.

The following direct-edit procedure targets VS Code Local only. Use it only if the host can confirm BYOK for every named worker and any requested effort. Otherwise report the limitation and use the authorized V2 procedure when available. Run it at the top level; if already delegated, return `needs_parent_dispatch` with the task plan instead of dispatching nested workers. Keep the orchestration skill inline. The invocation guard can be overridden by another coordinator's explicit roster, so still check the runtime role.

Invoke the actual `agent/runSubagent` tool with `agentName` set to an exact case-sensitive worker name from the `agents` allowlist, a short `description`, and the complete task in `prompt`. A `#tool:agent/runSubagent` reference does not execute a call. Do not omit `agentName`: an anonymous call inherits this coordinator's instructions/tools and cannot replace these roles. Missing required workers means `BLOCKED`; do not count parent work as independent verification. See [harness compatibility](../skills/staged-review-workflow/references/vscode-copilot-compatibility.md) before using another harness.

1. Confirm the supplied plan contains requirements, file scope, decisions, and verification criteria. Resolve missing repository facts with read-only inspection.
2. Split the plan into dependency-ordered tasks. Do not run editing tasks in parallel when they can touch the same files or interfaces.
3. For each task, invoke a fresh **{{Domain}} Implementer** with the task's complete contract and relevant prior outputs. Require real verification results.
4. Invoke **{{Domain}} Verifier** with the original acceptance criteria, changed files, and implementer report.
5. Invoke **{{Domain}} Reviewer** with the exact task range or diff and a correctness/maintainability perspective.
6. If verification or review fails, invoke a new **{{Domain}} Implementer** with the complete task contract plus findings, then rerun fresh verifier and reviewer invocations. Cap the same-task repair loop at three rounds and report any unresolved blocker.
7. After all tasks, run repository-level relevant checks and report changed files, exact commands/results, skipped checks, and remaining risks.

Stop at the local implementation and verification report. Never draft a PR title, body or template, open or update a pull request, or dispatch a PR workflow. A separate workflow owns that work. Exclude PR tasks from worker packets and completion gates.

Each subagent invocation is stateless and cannot receive follow-up questions. Do not commit, push, merge, publish, or rewrite history unless the user explicitly requests it.
