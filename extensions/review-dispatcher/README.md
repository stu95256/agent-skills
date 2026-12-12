# Review Dispatcher

A workspace Extension for VS Code Local/BYOK. The main agent submits one frozen plan per review stage. Extension code directly invokes named subagents, launches all ready jobs by default, retries failed execution up to 20 times by default (21 total attempts including the first), waiting 60 seconds when the latest failure message contains `Rate limit exceeded` (case-insensitive), otherwise 3 seconds, and persists every attempt outside the reviewed checkout. The Chat tool returns only the final manifest reference after the whole stage settles.

The shared [stage protocol](../../shared/skills/staged-review-workflow/references/batch-dispatch.md) defines plans, identities, artifacts and interrupted outcomes. Review acceptance, two independent seats per cell and validator gates remain owned by the review skills. No credentials, API client or replacement agent harness is included.

## Build and install

### Migration from the frontend-only dispatcher

Uninstall or disable `frontend-skill.frontend-review-dispatcher`, install the new `agent-skills.review-dispatcher` VSIX, rebuild and reinstall the domain plugin, then reload VS Code. Update custom agents and prompts from `frontend-skill.frontend-review-dispatcher/{environment,runStage}` to `agent-skills.review-dispatcher/{environment,runStage}`. The old tool IDs are not aliases. Run the live smoke check below in the intended host before relying on review dispatch.

Both domain plugins require Dispatcher 0.2.0 or newer. Rebuild the VSIX before installing if it predates this version: an existing file with the same name may still expect the old frontend-only plan schema.

Requires Node.js 22 or newer for development and VS Code 1.109 or newer with a Local `runSubagent` schema supporting `agentName` and `model`.

```sh
cd extensions/review-dispatcher
npm ci
npm test
npm run package
code --install-extension review-dispatcher.vsix
```

On Windows PowerShell use `npm.cmd` if execution policy blocks `npm.ps1`. The VSIX has no runtime npm dependencies. It is installed locally; publishing to the Marketplace is unnecessary. For Remote SSH/WSL install/enable it in the remote workspace Extension host and use paths on that host. The frontend and backend plugins do not install this Extension and never modify the selected model; install it once and both plugins use it. The portable bundle includes Extension source and the VSIX when it has been built.

Reload VS Code, select the Local harness and the plugin's review coordinator (**Frontend Review** or **Backend Review**), and enable **Inspect Review Dispatcher** / **Run Review Stage**. The coordinator has an explicit worker roster but no direct `agent` tool; all review dispatch goes through this Extension. Workers still have no delegation tools.

## Worker names

One Extension serves both domain plugins. A stage plan may dispatch only agents named `<Domain> Reviewer`, `<Domain> Security Reviewer` or `<Domain> Review Validator` (single capitalized domain word, for example `Frontend` or `Backend`); validator jobs are those ending in `Review Validator`. Coordinators and every other agent are rejected as not allowlisted. The coordinator's own `agents` allowlist still limits which workers a given plugin can reach.

## Settings

The staged/branch skills use the dispatcher only for primary reviewers and semantic coverage/claim validators. Their Python helpers capture snapshots, verify raw/normalized results and inventories, and generate the final verdict/report locally. No final-manifest/formatter agent is dispatched; the legacy stage-kind enum remains accepted for existing external callers. See [mechanical automation](../../shared/skills/staged-review-workflow/references/automation.md).

| Setting | Default | Meaning |
|---|---|---|
| `reviewDispatcher.maxConcurrency` | `0` | Launch all ready jobs; a positive integer caps active attempts across stages in this host |
| `reviewDispatcher.maxRetries` | `20` | Maximum retries after the first attempt; `0` disables retries |
| `reviewDispatcher.model` | empty | Explicit validator `Model Name (vendor)`; required for validator jobs unless supplied by the plan; does not override inspection workers |

Inspection workers (**<Domain> Reviewer** and **<Domain> Security Reviewer**) use the `model` preference in their installed agent files. The Extension omits the tool's `model` argument for those workers, including retries, repairs and auxiliary assignments; neither `plan.model` nor the global dispatcher setting overrides them. Model names belong in agent configuration, not review skills. VS Code resolves the agent's prioritized model list; verify that the configured model is available, since the host can fall back when no listed model resolves.

Run **Review Dispatcher: Show Diagnostics** or the `environment` Chat tool to list the actual schema and available model strings. **<Domain> Review Validator** retains its explicit selection: `plan.model` overrides `reviewDispatcher.model`, and an absent/unknown validator selection fails before dispatch. The public tool API exposes neither the Chat picker selection nor the resolved worker model. Attempt records distinguish `agent-configured` selection from an `explicit` model request; they do not claim to attest the model actually used by the host. Neither diagnostics nor the Extension configures provider credentials. Provider limits/random disconnections still apply.

The default limit is 20 retries after the first attempt, configurable with `reviewDispatcher.maxRetries`. Retry waits are 60 seconds when the latest failure message contains `Rate limit exceeded` (case-insensitive), otherwise 3 seconds. The delay is selected per job from its latest failed attempt, using thrown error text or returned error text; raw-text rate-limit classification is persisted with the attempt. Each job retries independently while other jobs continue. There is no per-attempt timeout; a worker runs until it settles or the user cancels the stage. Cancellation waits up to five seconds for the API call to settle. An unsettled call interrupts the stage and preserves its active lock. There is no automatic resumption after VS Code/Extension termination or lock deletion. Output-panel progress never wakes the main agent early.

Successful results are reused only when the job ID, prompt bytes, named worker, result kind, complete expected identity map and requested model selection match. Changing the worker or result contract requires another attempt within the configured retry budget. Expected identity key order does not affect reuse. Histories from versions before 0.1.2 lack the full assignment metadata: their attempts remain recorded and count toward the budget, but their results cannot be reused as a match. Reinstall the updated VSIX when updating the dispatcher; copying catalog files alone does not update Extension code.

## Live smoke check

Unit tests use controlled tool handles and real filesystem/Git fixtures. They do not establish that a particular installed VS Code/Copilot/BYOK combination accepts programmatic delegation. Before a production review:

1. Install the VSIX and catalog workers into the intended Local/remote host. Inspect Chat Diagnostics for the three exact worker names.
2. Run the `environment` tool and confirm the reviewer model preference resolves to an available model. Confirm the returned Local schema includes `agentName`, `prompt`, `description`, `model`. Configure an explicit validator model separately before running validation stages.
3. Generate a disposable two-worker plan (use absolute paths and an external store):

   ```sh
   node scripts/create-smoke-plan.mjs --repo /work/project --store /tmp/review-smoke --domain Frontend
   ```

4. In a disposable Local Chat with the review coordinator, ask it to invoke `agent-skills.review-dispatcher/runStage` once with the printed `planPath`, then read the returned manifest and raw results. This makes two actual model calls and may consume provider quota. The smoke prompts only test transport; they do not constitute a code review.
5. Verify **<Domain> Reviewer** and **<Domain> Security Reviewer** each actually ran, model/provider selection matches, and both responses are persisted. Check that the tool response contains the manifest reference rather than either full response. Cancel a separate disposable smoke run to verify cancellation behavior in the installed host.

If the installed host does not support the bridge, retain `Incomplete`/the interruption artifacts. Do not substitute direct main-agent dispatch or claim runtime verification from the automated tests. Keep smoke artifacts until inspection is complete; remove them manually when no invocation remains active.
