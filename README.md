# agent-skills

This repository produces two independent Agent Plugins for Copilot CLI review and VS Code Chat:

- `plugins/frontend/` - frontend skills, agents and instructions
- `plugins/backend/` - backend shared review workflows and backend agents

Shared project-curated content is vendored into each plugin at build time. The plugins do not share runtime files.

## Repository layout

```text
workflows/               design, implementation and review agents, skills, engines and docs
shared/                  reusable skills, common agents, runtime and instructions
domains/frontend/        frontend skills, config, overlays, docs and sources
domains/backend/         backend config, skeleton and domain profile
tools/skillkit/
tools/base64-transfer/
scripts/
tests/
plugins/                 generated plugin output
```

`plugins/` is generated. Edit `workflows/`, `shared/` and `domains/<domain>/`, then rebuild.

Each domain selects workflows in the top-level `workflows` list of its `plugin.config.json`. Frontend enables [design](workflows/design/workflow.json), [implementation](workflows/implementation/workflow.json) and [review](workflows/review/workflow.json). Backend enables review. Each workflow's `workflow.json` lists the skills and agent templates to install. By default the domain tracks skill provenance in `sources.json`. Set `"catalog": "shared"` for a package tracked in `shared/CURATED.md`. The builder prefixes agent IDs with the domain and applies domain overlays last. The `expected.workflows` list checks installed skill IDs.

Keep workflow-specific code, contracts and guides next to the manifest. Put domain-specific routing in `domains/<domain>/overlays/` and independent utilities in `shared/`. The implementation CLI in `scripts/` loads the engine from `workflows/implementation/engine/`, which reads the design handoff schema and exports commit IDs for optional independent review.

Design, implementation and review use [one BYOK runtime](shared/runtime/copilot/) for Copilot CLI discovery, model and effort selection, isolated workers, retries and usage. The builder includes one copy at `runtime/copilot/` in each plugin. Transfer the entire plugin directory. Configure Copilot CLI and BYOK providers on the destination machine.

[Shared preferences](shared/runtime/copilot/preferences.py) handle JSON storage, role validation and terminal choices. Scheduling defaults live in `dispatch.json`. Review and Implementation keep their own choices in `review.json` and `implementation.json` under `~/.config/agent-skills/`. Each workflow checks model availability and its own authorization rules before dispatch.

### Worker scheduling

Each review stage or implementation run defaults to 6 simultaneous workers and 10 seconds between starts. Interactive reviews confirm separate settings in `~/.config/agent-skills/review.json` before capture. From either plugin root, run the following commands to inspect, change or reset the shared preferences in `~/.config/agent-skills/dispatch.json`.

```sh
python3 runtime/copilot/settings.py
python3 runtime/copilot/settings.py --max-concurrency 3 --launch-interval 0.5
python3 runtime/copilot/settings.py --reset
```

For a one-time override, supply either flag to `run-stage` or an implementation dispatch command. Use `unlimited` to allow every ready job in a batch to start, subject to dependencies and implementation worktree slots. Large batches can consume substantial resources. The interval applies to actual starts, including retries. Independent commands have separate limits. Design launches one validator.

## Quick start

```powershell
python -m pip install -r requirements-dev.txt
python scripts/build.py --plugin all
python scripts/validate.py --plugin all
python -m unittest discover -v -s tests
```

Build or validate one plugin:

```powershell
python scripts/build.py --plugin frontend
python scripts/validate.py --plugin backend
```

Install a plugin through VS Code:

1. Run **Chat: Open Customizations**.
2. Open **Plugins**.
3. Use **Install Plugin from Source**.
4. Select `plugins/frontend` or `plugins/backend`.

Do not copy plugins into `~/.copilot` or install them as a second personal customization catalog.

## BYOK worker discovery

Design, Implementation and Review query the installed Copilot CLI through [ACP over stdio](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server). Configure BYOK on each host, then confirm the models in `/model`. Discovery creates a temporary offline session, switches the active model to read its effort options and sends no inference prompt. It requires an ACP-capable CLI and never falls back to GitHub authentication. The worker receives only the selected profile and model. The plugin does not assign an endpoint or port. Prefer HTTPS because plain HTTP exposes credentials and prompts in transit.

## Frontend design

Choose **Frontend Design** in VS Code Chat or run `copilot --plugin-dir ./plugins/frontend --agent frontend-design` from this repository. For independent BYOK validation use `python3 plugins/frontend/skills/frontend-design-workflow/scripts/design_dispatch.py models --pick`. See the [design discussion guide](workflows/design/docs/FRONTEND_DESIGN.zh-TW.md) for MCP scope, model selection and handoff examples.

## Frontend implementation

Use [the adoption checklist](shared/docs/SKILL_SOURCE_POLICY.md) before adding skills or agents. For a reproducible Node regression, [opt into one test-first case per task](workflows/implementation/skills/incremental-implementation/references/implementation-v2.md#驗收證據與回歸測試). Static checks and package exits remain distinct from verified behavior.

Frontend implementation runs exclusively through the V2 Copilot CLI worktree controller on Ubuntu or another standalone CLI host (the legacy V1 VS Code Local subagent mode has been removed). Use the [V2 CLI](workflows/implementation/docs/implementation-v2/CLI.zh-TW.md) to inspect a repository, validate a plan, simulate parallel tasks or test Git integration in a fresh temporary repository. The [V2 specification](workflows/implementation/docs/implementation-v2/SPEC.zh-TW.md) describes the worktree engine. Implementation ends with an isolated local patch and verification evidence; a separate workflow handles pull requests.

After deploying `plugins/frontend/` to Ubuntu, launch `copilot --plugin-dir ./plugins/frontend --agent frontend-implementation` or run `uv run plugins/frontend/skills/incremental-implementation/scripts/implementation.py runtime --pick` to select BYOK models and reasoning efforts for all three roles. See the [standalone plugin guide](plugins/frontend/skills/incremental-implementation/references/implementation-v2.md). In the source checkout, use the [M4 lab prompt](.github/prompts/frontend-implementation-lab.prompt.md) or `uv run scripts/implementation.py runtime` to check standalone Copilot CLI support. The optional `copilot-lab` exercise runs three isolated sessions against a built-in HTML task. Remote model calls may incur charges.

Run `uv run scripts/implementation.py orders-lab --offline` with Node.js 18+ for a four-task orders page with parallel worktrees, bounded repairs and Node checks. This mode uses fixed worker responses. See the [CLI guide](workflows/implementation/docs/implementation-v2/CLI.zh-TW.md) for preview instructions and the optional 13-session Copilot run.

For an approved project, [source-check and source](workflows/implementation/docs/implementation-v2/SOURCE.zh-TW.md) prepare a local patch from explicitly authorized committed files. The [source prompt](.github/prompts/frontend-implementation-source.prompt.md) guides source-checkout sessions, and the target checkout stays unchanged.

Select `frontend-implementation` from the deployed `plugins/frontend` bundle (`copilot --plugin-dir ./plugins/frontend --agent frontend-implementation`), or select [frontend-implementation-v2](.github/agents/frontend-implementation-v2.agent.md) in this source checkout (`copilot --agent=frontend-implementation-v2`). Chat confirms [implementation settings](workflows/implementation/skills/incremental-implementation/references/implementation-v2.md) before execution. Use `source --interactive` in a terminal, `source --unattended` for automation and `source-resume` after interruption. A verified local patch has `deliveryStatus: ready`. Its `reviewHandoff` identifies the isolated repo and commits for optional independent Branch Review. See [M4 acceptance](workflows/implementation/docs/implementation-v2/ACCEPTANCE.zh-TW.md) for offline and platform checks.

## Review through Copilot CLI

See the [Ubuntu and Multica deployment guide](workflows/review/docs/UBUNTU_REVIEW.zh-TW.md) and [Copilot CLI migration plan for Ubuntu and Multica](workflows/review/docs/COPILOT_CLI_REVIEW_MIGRATION.zh-TW.md). The same Python engine serves a terminal, VS Code Chat through its terminal, and Multica. Deep and Light use an authenticated standalone Copilot CLI with independently configured worker models. Never rely on a VS Code shim.

Choose **Frontend Review** or **Backend Review** and ask for `staged review` or `branch review topic into master`. Both default to Deep. To request a lighter pass, use `light staged review`, `輕量 branch review topic into main` or `quick staged review`. All profiles use Git and Python 3.10+ to inspect frozen index or commit data.

| Profile | Primary review | Independent checks |
|---|---|---|
| Deep (default) | Two independent reviewers per skill and scope | Every candidate and all coverage |
| Light (explicit `light` or `輕量`) | One reviewer per skill and scope | Every candidate, plus high-risk or reassigned coverage |
| Quick (explicit) | One direct pass, no workers | Self-check only, no formal approval |

Use a trusted plugin installed outside the reviewed checkout. Review workers use only BYOK models from `COPILOT_PROVIDERS_CONFIG` (default `~/.copilot/providers.json`). Use full `provider/id` values. Interactive reviews show the last settings and ask whether to edit. Choose 1, 2 (default), 4 or 8 independent reviewers per scope, then choose each role’s model and effort from Copilot, concurrency and launch interval one at a time. For unattended runs set `REVIEW_MODEL` and `REVIEW_VALIDATOR_MODEL` in advance. Optional `REVIEW_EFFORT` and `REVIEW_VALIDATOR_EFFORT` each accept a supported level or `default`. See the [Ubuntu guide](workflows/review/docs/UBUNTU_REVIEW.zh-TW.md) for worker credentials and terminal selection. After [routing](workflows/review/skills/staged-review-workflow/references/batch-dispatch.md#run-review), `review_packets.py run` handles primary review, validation and reporting. Use `resume` only after an inspection pause. Each worker uses a fresh session with only its own frozen input. Missing capabilities or evidence leave the review incomplete.

```bash
export REVIEW_PLUGIN_DIR="$bundle/plugins/backend"
scripts="$REVIEW_PLUGIN_DIR/skills/staged-review-workflow/scripts"
python3 "$scripts/review_dispatch.py" doctor --plugin-dir "$REVIEW_PLUGIN_DIR"
# Start from a clean control directory. Give the coordinator the explicit target repo path.
copilot --plugin-dir "$REVIEW_PLUGIN_DIR" --agent backend-review
```

Use frontend and frontend-review together for the other domain. [Evaluation instructions](workflows/review/docs/REVIEW_EVALUATION.md) cover the four blind cases and scoring. Older plans with no profile retain Deep requirements.

## Sources and manifests

- [前端技能維護指南（專案版本、工具限制與離線文件）](./FRONTEND_SKILL_MAINTENANCE.md)
- Frontend upstream pins: [domains/frontend/sources.json](./domains/frontend/sources.json)
- General update policy: [shared/docs/SKILL_SOURCE_POLICY.md](./shared/docs/SKILL_SOURCE_POLICY.md)
- Project-curated registry: [shared/CURATED.md](./shared/CURATED.md)

```powershell
python scripts/sync_sources.py check --plugin frontend
python scripts/sync_sources.py sync --plugin frontend --check
python scripts/sync_sources.py manifest --plugin frontend
python scripts/sync_sources.py check --plugin backend
```

`check` validates local metadata and file presence only. `sync` (or `check --remote`) fetches the primary pinned revisions into temporary repositories and prints differences without changing local skills. Records listing additional retained sources require separate manual review. Run the scanner and follow the source policy before accepting changes.

## Base64 transfer

Use [tools/base64-transfer](./tools/base64-transfer/README.md) to package both generated plugins and the Ubuntu guide for text-only transfer.

Never store API keys, access tokens, cookies, passwords or credentials in skills, manifests, examples or validation output.
