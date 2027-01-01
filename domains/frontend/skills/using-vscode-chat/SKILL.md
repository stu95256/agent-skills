---
name: using-vscode-chat
description: Use when starting VS Code Chat work that should follow installed personal skills and agents.
license: MIT
---

# Using VS Code Chat

Confirm the active harness and installed plugin source in **Chat: Open Customizations**. Install the built domain plugin through **Chat: Install Plugin from Source**. Check for conflicting personal or project roles. A repository's packaging directories alone do not establish discovery.

## Staged and branch review

Select the top-level **Frontend Review** agent or start `copilot --plugin-dir "$REVIEW_PLUGIN_DIR" --agent frontend-review` in a trusted terminal. Verify that `REVIEW_PLUGIN_DIR` points to the trusted absolute path of the complete frontend plugin. Use its selected workflow and Python scripts with the explicit repository path. For staged changes, verify the actual checkout and its index.

Deep is the default. Only use Light or Quick on explicit request. Deep and Light use `review_dispatch.py` with separate Copilot CLI processes and independent `REVIEW_MODEL` and `REVIEW_VALIDATOR_MODEL` settings. Confirm the previous review settings before capture and offer sequential editing. Missing required capabilities or evidence means `Incomplete`. Quick inspects the frozen scope directly, rechecks the snapshot and discloses the lack of independent verification. It cannot approve. See the [compatibility guide](../../../../workflows/review/skills/staged-review-workflow/references/vscode-copilot-compatibility.md).

## Isolated implementation

**Frontend Implementation** runs through standalone Copilot CLI on Ubuntu (`copilot --plugin-dir "$PLUGIN_DIR" --agent frontend-implementation`), driving the packaged V2 controller (`skills/incremental-implementation/scripts/implementation.py`) with external BYOK policy, isolated Git worktrees, patch output and an optional handoff to independent Review. Do not invoke `agent/runSubagent` or edit a target checkout directly for implementation runs.

## Local skill authoring

VS Code Skill Creator still depends on VS Code Local. Check the harness and actual tool schema. Use **Chat: Manage Language Models** to configure a BYOK provider with tool calling when needed. VS Code provider settings do not configure separate Copilot CLI processes.

1. Run the coordinator at the top level. Keep nested delegation disabled.
2. Invoke `agent/runSubagent` only for a discovered, allowed worker. Supply the exact `agentName`, `description` and a complete `prompt`. Missing a required worker blocks that gate.
3. Local calls are stateless. Include decisive evidence in the final text or verified artifacts.
4. Parallelize independent read-only work. Avoid pinning worker models unless a route has been tested.
5. Verify actual tool activity and results. Report missing evidence, provider limits and failed checks.

## Context

Use `using-agent-skills` to select only relevant engineering skills. Read supporting references at the step that needs them. Keep scope, retry limits and verification gates in durable artifacts across context compaction.
