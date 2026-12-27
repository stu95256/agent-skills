# Review Dispatcher

A workspace Extension for VS Code. With a Chat token the dispatcher calls runSubagent. Without one it starts an independent Copilot SDK client per stage and creates a named session for each attempt. The main agent submits one frozen plan per review stage. Extension code directly invokes named subagents, launches all ready jobs by default, retries failed execution up to 20 times by default (21 total attempts including the first), waiting 60 seconds when the latest failure message contains `Rate limit exceeded` (case-insensitive), otherwise 3 seconds, and persists every attempt outside the reviewed checkout. The Chat tool returns only the final manifest reference after the whole stage settles.

The shared [stage protocol](../../shared/skills/staged-review-workflow/references/batch-dispatch.md) defines plans, identities, artifacts and interrupted outcomes. Review acceptance, two independent seats per cell and validator gates remain owned by the review skills. The SDK uses the extension host Copilot CLI login. The VSIX contains no credentials.

## Build and install

### Migration from the frontend-only dispatcher

Uninstall or disable `frontend-skill.frontend-review-dispatcher`, install the new `agent-skills.review-dispatcher` VSIX, rebuild and reinstall the domain plugin, then reload VS Code. Update custom agents and prompts from `frontend-skill.frontend-review-dispatcher/{environment,runStage}` to `agent-skills.review-dispatcher/{environment,runStage}`. The old tool IDs are not aliases. Run the live smoke check below in the intended host before relying on review dispatch.

Both domain plugins require Dispatcher 0.2.0 or newer. Rebuild the VSIX before installing if it predates this version: an existing file with the same name may still expect the old frontend-only plan schema.

Requires Node.js 22 or newer for development and VS Code 1.109 or newer for dispatch. Native Chat requires a `runSubagent` schema supporting `agentName` and `model`.

```sh
cd extensions/review-dispatcher
npm ci
npm test
npm run package
code --install-extension review-dispatcher.vsix
```

On Windows PowerShell use `npm.cmd` if execution policy blocks `npm.ps1`. The VSIX includes the Copilot SDK and build-host runtime. Build per target platform with optional dependencies enabled from this repository so the worker bundler can read both domain plugins. It is installed locally; publishing to the Marketplace is unnecessary. For Remote SSH/WSL install/enable it in the remote workspace Extension host and use paths on that host. The frontend and backend plugins do not install this Extension and never modify the selected model; install it once and both plugins use it. The portable bundle includes Extension source and the VSIX when it has been built.

Reload VS Code, select a Copilot SDK session or a native harness exposing `runSubagent` and the plugin's review coordinator (**Frontend Review** or **Backend Review**), and enable **Inspect Review Dispatcher** / **Run Review Stage**. The coordinator has an explicit worker roster but no direct `agent` tool; all review dispatch goes through this Extension. Workers still have no delegation tools.

## Copilot SDK sessions (0.3.0)

Install the VSIX for your extension host platform. Authenticate Copilot CLI on that host with `copilot login`. Run the Dispatcher diagnostics command to see `sdkStatus.models` or the startup error. The SDK uses its own credentials and model catalog. VS Code BYOK settings and the parent Chat session are independent of the child sessions.

Run **評審派送器：選擇模型** to open three side-by-side dropdown groups for primary, validation and shared fallback. Changes save immediately to user settings. Workspace settings take priority. Use **直接選擇** on a stage setting to open only its model list.

Run **評審派送器：選擇思考程度** to configure reasoning effort per SDK model ID across all workers and stages. The SDK mapping picker also prompts for effort when the model advertises levels. **使用模型預設值** removes the override. An explicit `none` is sent as advertised. Stale selections block dispatch before launch. The stage manifest records explicit levels by job in `execution.sdkReasoningEfforts`. Native VS Code Chat uses the host's reasoning settings.

For tokenless runs choose **Copilot SDK 模型對應**, then a VS Code label or an unspecified reviewer's worker name, then an approved SDK ID. This writes `reviewDispatcher.sdkModels`. Mapping routes prompts to the selected SDK model. It does not transfer VS Code BYOK credentials. If your corporate model is only registered in VS Code, use native Chat for that model. Validators require explicit selection. Missing mappings fail before launch.

The SDK build embeds the six frontend/backend worker prompts. Rebuild after changing these agents. Workers can view and search files. The permission handler approves only read requests within the repository or evidence store. Shell commands, edits and nested delegation are excluded. Each attempt waits up to one hour for its response. SDK sessions use the authenticated account's quota. Use a fresh smoke plan for each transport.

## Worker names

One Extension serves both domain plugins. A stage plan may dispatch only agents named `<Domain> Reviewer`, `<Domain> Security Reviewer` or `<Domain> Review Validator` (single capitalized domain word, for example `Frontend` or `Backend`); validator jobs are those ending in `Review Validator`. Coordinators and every other agent are rejected as not allowlisted. The coordinator's own `agents` allowlist still limits which workers a given plugin can reach.

## Settings

The staged/branch skills use the dispatcher only for primary reviewers and semantic coverage/claim validators. Their Python helpers capture snapshots, verify raw/normalized results and inventories, and generate the final verdict/report locally. No final-manifest/formatter agent is dispatched; the legacy stage-kind enum remains accepted for existing external callers. See [mechanical automation](../../shared/skills/staged-review-workflow/references/automation.md).

| Setting | Default | Meaning |
|---|---|---|
| `reviewDispatcher.maxConcurrency` | `0` | Launch all ready jobs; a positive integer caps active attempts across stages in this host |
| `reviewDispatcher.maxRetries` | `20` | Maximum retries after the first attempt; `0` disables retries |
| `reviewDispatcher.primaryModel` | empty | Highest-priority `Model Name (vendor)` for the `primary` stage |
| `reviewDispatcher.validationModel` | empty | Highest-priority `Model Name (vendor)` for the `validation` stage |
| `reviewDispatcher.model` | empty | Shared fallback for either stage when its own setting is empty |

For `primary` and `validation`, the Dispatcher checks the stage-specific setting first, then `reviewDispatcher.model`, then `plan.model`. With no selection, reviewer jobs use the installed agent configuration and validator jobs require an explicit model. An unavailable selected model fails preflight. Consider assigning the stronger reasoning model to validation, which checks the evidence for coverage and candidate findings.

For `repair`, each job uses its own `model` or inherits the last attempt's selection for the same run and job ID. When replacing or splitting a job under a new ID, carry over its recorded explicit model in `jobs[].model`. A new reviewer job with no explicit model uses its agent configuration. For compatibility, a validator repair with no prior attempt or job model can use the repair plan's `model`.

Run **Review Dispatcher: Show Diagnostics** or the `environment` Chat tool to list the actual schema and available model strings. Attempt records show whether the Extension requested an `explicit` model or deferred to the installed agent configuration. VS Code manages the Chat picker and the model actually resolved for workers.

The default limit is 20 retries after the first attempt, configurable with `reviewDispatcher.maxRetries`. Retry waits are 60 seconds when the latest failure message contains `Rate limit exceeded` (case-insensitive), otherwise 3 seconds. The delay is selected per job from its latest failed attempt, using thrown error text or returned error text; raw-text rate-limit classification is persisted with the attempt. Each job retries independently while other jobs continue. There is no per-attempt timeout; a worker runs until it settles or the user cancels the stage. Cancellation waits up to five seconds for the API call to settle. An unsettled call interrupts the stage and preserves its active lock. There is no automatic resumption after VS Code/Extension termination or lock deletion. Output-panel progress never wakes the main agent early.

Successful results are reused only when the job ID, prompt bytes, named worker, result kind, complete expected identity map and requested model selection match. Changing the worker or result contract requires another attempt within the configured retry budget. Expected identity key order does not affect reuse. Histories from versions before 0.1.2 lack the full assignment metadata: their attempts remain recorded and count toward the budget, but their results cannot be reused as a match. Reinstall the updated VSIX when updating the dispatcher; copying catalog files alone does not update Extension code.

## Live smoke check

Unit tests use controlled tool handles and real filesystem/Git fixtures. They do not establish that a particular installed VS Code/Copilot/BYOK combination accepts programmatic delegation. Before a production review:

1. Install the VSIX and catalog workers into the intended Local/remote host. Inspect Chat Diagnostics for the three exact worker names.
2. Run the `environment` tool and inspect `sdkStatus` for SDK sessions. For native Chat confirm the returned tool schema includes `agentName`, `prompt`, `description`, and `model`. Check that the Dispatcher setting, plan selection, or installed reviewer preference you intend to use matches an available model. Validation requires a Dispatcher setting or plan selection.
3. Generate a disposable two-worker plan (use absolute paths and an external store):

   ```sh
   node scripts/create-smoke-plan.mjs --repo /work/project --store /tmp/review-smoke --domain Frontend
   ```

4. In a disposable Chat session (test native Chat and Copilot SDK separately) with the review coordinator, ask it to invoke `agent-skills.review-dispatcher/runStage` once with the printed `planPath`, then read the returned manifest and raw results. This makes two actual model calls and may consume provider quota. The smoke prompts only test transport; they do not constitute a code review.
5. Verify **<Domain> Reviewer** and **<Domain> Security Reviewer** each actually ran, model/provider selection matches, and both responses are persisted. Check that the tool response contains the manifest reference rather than either full response. Cancel a separate disposable smoke run to verify cancellation behavior in the installed host.

If the installed host does not support the bridge, retain `Incomplete`/the interruption artifacts. Do not substitute direct main-agent dispatch or claim runtime verification from the automated tests. Keep smoke artifacts until inspection is complete; remove them manually when no invocation remains active.
### Native Settings dropdowns

Install the base VSIX and activate the corporate model provider. Run **評審派送器：產生原生模型下拉選單安裝檔** and select the original VSIX of the same version. Save the generated VSIX outside shared folders because its settings schema includes model labels and vendor names. Install it with **Extensions: Install from VSIX** and reload the window. In Settings search for `@ext:agent-skills.review-dispatcher`. Model, Primary Model and Validation Model now offer the captured models directly. Repeat after a catalog change or upgrade. The base package offers only the fallback entries until this step. Existing custom strings remain readable by the dispatcher.

