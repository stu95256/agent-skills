# VS Code Chat Custom Agents

These agent files target **VS Code Local** (`target: vscode`). Native Copilot is a different harness with different delegation and supported frontmatter. The target field does not select the running harness. See [compatibility and actual invocation arguments](../../../shared/skills/staged-review-workflow/references/vscode-copilot-compatibility.md).

## User-facing agents

- `Frontend Implementation`
- `Frontend Review` — selects staged or branch review mode
- `VS Code Skill Creator`

## Protected workers

- `Frontend Implementer`
- `Frontend Verifier`
- `Frontend Reviewer`
- `Frontend Security Reviewer`
- `Frontend Review Validator`
- `Skill Trigger Evaluator`
- `Skill Description Optimizer`

Workers use `user-invocable: false`, which is VS Code's documented pattern for agents that are hidden from the picker but available for subagent invocation. They intentionally do not set `disable-model-invocation: true`, because that field blocks general model-initiated subagent use. Coordinators still restrict their own worker roster with explicit `agents` allowlists.

Local implementation/Skill-creation coordinators invoke fresh stateless workers through `#tool:agent/runSubagent`, explicitly selecting a worker with `agentName` and providing `description` and the complete assignment in `prompt`. **Frontend Review** instead submits one external stage plan through `agent-skills.review-dispatcher/runStage`; Extension code invokes the named workers, manages retries and saves results. Inspection workers use the model preference in their agent files; validators retain explicit plan/settings selection. Its main agent has no direct `agent` tool. Omitting `agentName` inherits the current agent; catalog coordinators/dispatchers do not use that fallback. All three coordinators guard top-level invocation and keep their orchestration skills inline; all seven workers explicitly set `agents: []`. They do not require nested subagents.

These files are packaged by `scripts/build_plugin.py` into `plugin/com.github.copilot/agents`; Local UI-created user agents can instead live in Profile storage. Check actual discovery before dispatch. See [setup and BYOK configuration](../../../shared/docs/VS_CODE_CHAT_SETUP.zh-TW.md).

Select `Frontend Review` at the top level; it sets `disable-model-invocation: true` to discourage accidental nested orchestration. Explicit Quick uses direct read-only inspection without the Extension and cannot approve. Deep and Light in another top-level agent require the Extension tools and named workers. The [batch protocol](../../../shared/skills/staged-review-workflow/references/batch-dispatch.md) defines stage-plan inputs and returned manifests. Worker execution is owned by the Extension. Each complete stage returns only a manifest reference; the main agent retrieves all job outcomes/raw/normalized artifacts in bounded chunks before continuing. The [runtime/evidence protocol](../../../shared/skills/staged-review-workflow/references/runtime-and-evidence.md) retains finite semantic repair budgets and schema-v3 acceptance gates. Compact JSON is preferred; optional counts/end markers do not gate quorum.

The coordinator and its Extension executor preserve source bytes/provenance, exact returned worker text before parsing, and packet/ledger versions in an append-only evidence store outside the reviewed checkout. Coverage validators receive readable immutable raw/normalized references and normalization provenance. The [evidence helper](../../../shared/skills/staged-review-workflow/scripts/review_evidence.py) provides deterministic capture and verification; store persistence never authorizes edits to reviewed files.

The review coordinator's `ado/*` and `ado-remote-mcp/*` tool namespaces support common Azure DevOps MCP server names when connected. A custom MCP server name must be enabled under its actual namespace in the coordinator tool selection and the catalog validator's tool allowlist; discovery never assumes tools exist. Azure text is captured read-only by the coordinator and supplied to the auxiliary worker. Missing MCP is a disclosed optional skip. No Azure write operation is part of review.

Deterministic single-pass procedures, such as generating a staged commit subject, remain Agent Skills instead of occupying the agent picker. Closely related review scopes share the parameterized `Frontend Review` coordinator while retaining their separate policy Skills.
