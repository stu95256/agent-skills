# Copilot CLI and VS Code Chat

## Review tool boundary

Use the installed [Python stage interface](batch-dispatch.md) through a terminal for staged and branch review. Use the same CLI and trusted absolute plugin path from VS Code, a shell or Multica. Verify the selected domain before capture. No host delegation API, shared session or inherited model participates in the quorum.

The remaining notes concern other Local workflows only, including implementation task review and Skill Creator.

## Direct Local calls for other workflows

Read the exposed tool schema. In the checked upstream implementation, `prompt` and `description` are required; `agentName` and `model` are optional. Named-worker workflows supply `agentName` for a discovered, allowed worker. `#tool:agent/runSubagent` is a prompt reference: printing this text or a JSON example does not execute a tool.

Example arguments, populated before an actual tool invocation:

```json
{
  "agentName": "{{Domain}} Reviewer",
  "description": "Review query mutation correctness",
  "prompt": "{COMPLETE_FROZEN_ASSIGNMENT_AND_POPULATED_REVIEWER_PROMPT}"
}
```

Task criteria, evidence and requested response format belong **inside `prompt`**, not additional tool arguments. An explicit tool `model` takes precedence over agent frontmatter; follow the selected workflow's model policy.

Omitting `agentName` uses the current agent's configuration. Do not use that fallback to bypass a missing/disallowed worker. A generic single-task review may use an inherited-role invocation only when the parent instructions/tools are compatible, with that limitation disclosed; it cannot fill staged/branch review quorum.

The checked schema has no `maxTokens`, `max_output_tokens`, `response_format`, `output_schema`, `tools`, `resume`, `session_id` or `run_in_background` argument. Do not pass those fields from another host. Recheck the actual schema if a future version exposes new capabilities. Use the named worker's frontmatter to configure tools. Token targets and preferred output fields are task instructions, not runtime settings or enforced structured output.

## Direct-call results

Local returns the worker's final text as a tool result. The parent must not assume it receives all worker tool outputs or a conversation transcript. Decisive excerpts must be in the final result or acquired separately by the coordinator.

Inspect the result under the selected workflow's acceptance criteria. A tool error or `Agent completed with no output` does not establish task completion. Markdown cannot force structured output or configure output limits; do not infer missing evidence from a summary.

Local normally completes the invocation before returning its result. Do not invent a native wait/resume/session API. If the actual host exposes a deferred operation, use only that host's documented completion mechanism. Further review or repair uses a new call with a complete prompt. Concurrent independent calls may be scheduled within actual tool/model limits.

## Configuration checks

- The shared Reviewer permits read and search for task packets. For CLI review the dispatcher mounts a copy with an empty tool list. For Local-only workers, `user-invocable: false` hides them from the picker without disabling normal delegation. `agents: []` and no agent tool prevent recursive work in Local. A custom worker's tool list can override the parent's selected list; do not assume an anonymous invocation has the same restrictions.
- Skills: these review Skills load inline by default. Do not add `context: fork` to a coordinator Skill: that would place its delegation workflow in a subagent and conflict with the single-level plan. Reading a Skill supplies criteria, not a new agent/tool registration.
- MCP: `<server name>/*` is valid only for actually configured and enabled tools. It does not connect/authenticate a server. Prompt-file tool lists can override custom-agent lists in Local; inspect effective tools if Azure or delegation is unexpectedly absent.
- Discovery: repository-root `skills/` and `agents/` are packaging directories, not default discovery locations. Use the catalog installer or configured supported locations, then check Open Customizations and Chat Diagnostics. Confirm actual named worker calls in a disposable Local session before claiming runtime verification.

## Official sources

- [VS Code subagents](https://code.visualstudio.com/docs/agents/run/subagents): separate Local/native harness behavior, self-contained stateless calls, model selection and default nesting restriction.
- [Custom agent file reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference): `target` interpretation, tool lists, agent roster/visibility and MCP namespaces.
- [Copilot migration FAQ](https://code.visualstudio.com/docs/agent-customization/migrate-customizations#why-does-my-coordinators-subagent-invocation-stop-working): `runSubagent` and native `task` require different invocation/configuration checks.
- [Agent Skills](https://code.visualstudio.com/docs/agent-customization/agent-skills): supported discovery locations and experimental forked Skill execution.
- [Microsoft's Local runSubagent implementation](https://github.com/microsoft/vscode/blob/main/src/vs/workbench/contrib/chat/common/tools/builtinTools/runSubagentTool.ts): `IRunSubagentToolInputParams`, `getToolData`, inherited current-agent configuration, returned text and error handling. This is checked upstream source, not proof of the installed build's implementation; the exposed session schema remains authoritative.
- [BYOK configuration](https://code.visualstudio.com/docs/agent-customization/language-models): Local versus native Copilot setup, tool-calling requirements, provider limits and utility models.
- [Custom agent discovery](https://code.visualstudio.com/docs/agent-customization/custom-agents#local-harness-locations-and-migration) and [instruction discovery](https://code.visualstudio.com/docs/agent-customization/custom-instructions#instructions-file-locations): Local Profile storage, supported locations and diagnostics.
