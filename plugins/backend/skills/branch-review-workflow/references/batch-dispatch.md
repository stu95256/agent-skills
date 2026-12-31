# Copilot CLI stage procedure

Use one trusted, absolute `REVIEW_PLUGIN_DIR` for the requested domain. Read this file and execute scripts from that installed plugin, even when the entry skill was renamed on injection. Never infer the plugin root from the current directory, reviewed files or neighboring injected skills. Only the top-level coordinator launches stages. Workers never call tools. Keep review code, session state and evidence outside the reviewed checkout and Git directories. Require Python 3.10+, Git and a standalone Copilot CLI.

## Prepare once

Verify the folder, domain and coordinator source before proceeding. Use a private external store per run. A worker uses a new temporary HOME and COPILOT_HOME. Workers use only BYOK models from an isolated Copilot ACP session with the current host’s private provider configuration. Always use the full `provider/id`. Never request credentials in chat or switch providers on failure. Consult the Ubuntu deployment guide before first use. Do not include credentials in a prompt, plan or artifact. Review saves CLI output, session events and worker replies without credential filtering. Keep these files private and check them before sharing.

The following commands use Bash variables. Quote paths on all platforms. `repo` is the verified root, `store` the private directory used for [capture](capture.md), and `snapshot` the full capture descriptor ID. Use terminal equivalents on Windows.

```bash
plugin="$REVIEW_PLUGIN_DIR"
scripts="$plugin/skills/staged-review-workflow/scripts"
dispatch="$scripts/review_dispatch.py"
packets="$scripts/review_packets.py"
python3 "$dispatch" doctor --plugin-dir "$plugin"
```

This check does not contact a model. Missing capabilities mean `Incomplete`. Never silently retry through a different provider, host tool or profile. Live probes consume quota and require an explicit acceptance test.

## Choose worker models

Use the saved scheduling preferences without asking on each run. `models` reports `scheduling`. Omit scheduling flags unless the user requests an override for this run. Pass the same overrides to every stage. `--max-concurrency` accepts a positive integer or `unlimited`. `--launch-interval` is the minimum number of seconds between worker starts within a stage, including retries. Defaults are 6 workers and 10 seconds. Only persist a change when explicitly requested, using `python3 runtime/copilot/settings.py` from the plugin root with the same options.

Once per nonempty Deep or Light run, execute `python3 "$dispatch" models`. Skip for Quick. The command queries `copilot --acp --stdio` without sending a prompt. It returns BYOK models, their supported reasoning levels (`efforts` keyed by full model ID), and optional presets for each role. Catalog membership does not prove access.

1. Keep `configured` IDs from `REVIEW_MODEL` and `REVIEW_VALIDATOR_MODEL`. For `missing` roles, present `choices` using the host's question picker (`ask_user` when available) or a numbered list in the user's language. Allow one shared selection or separate selections in primary, validator order. Wait for explicit choices.
2. Even when both models are preset, check `configuredEfforts` from `REVIEW_EFFORT` and `REVIEW_VALIDATOR_EFFORT`. For each unset role with supported levels, ask for reasoning effort using only `default` and the chosen model's `efforts` list. Offer independent choices even for a shared model. A shared effort must be supported by all remaining roles with effort options. In the terminal picker, enter `all high` when available or `all default` to apply model defaults. Presets are preserved. Explain that `default` omits the CLI flag. For an empty list use `default` without asking. Reject incompatible presets.
3. Record exact IDs and levels in the top-level `models` and `efforts` fields of routes.json. The packet builder pins them for both stages. Keep choices local to this run. Never infer from the chat model, pass user text to a shell or rely on shell variables persisting across calls.
4. Stop on cancellation. If unattended, report `Incomplete` for missing model IDs and use `default` for unset efforts. On lookup failure check CLI support for ACP model switching, the private BYOK configuration and both provider/id values. Never call terminal-only `--pick` from a tool.

## Plan and primary stage

After [routing](skill-routing.md), save a UTF-8 object as `$store/routes.json`. Supply actual changed paths and required pinned callers. A minimal example follows.

```json
{
  "profile": "deep",
  "models": {"primary":"<reviewer-id>","validator":"<validator-id>"},
  "efforts": {"primary":"default","validator":"default"},
  "scopes": [
    {"skill":"code-review-and-quality","paths":["src/key.ts"],"context":["src/caller.ts"],"risk":"routine"},
    {"skill":"query-cache-review","paths":["src/key.ts"],"question":"Does locale still disambiguate cached labels?","risk":"routine"}
  ],
  "limits": [],
  "required_gaps": [],
  "azure_skip": "沒有可識別的 Azure PR 或工作項目"
}
```

The second scope illustrates frontend only. Use the actual domain table. Cover every changed path once with the baseline. One scope groups related files with one Skill, risk and question. For a large Skill set `criteria` to a nonempty list of relevant Markdown resources relative to its directory, including SKILL.md only if applicable. Omission injects SKILL.md, or the exact query criteria for query-cache-review. Use `context` for pinned caller/config/test paths and `evidence` for additional verified object descriptors. Confirm provenance before use. Include security criteria per routing. For backend set `security:true` on affected baseline scopes. Frontend uses secpriv-code-review. High risk is the safe default. Use `split:true` on split scopes. Missing material inputs need [recovery](recovery.md) or required gaps. Never select routine risk to reduce work.

```bash
python3 "$packets" plan --plugin-dir "$plugin" --repo "$repo" --store "$store" \
  --snapshot "$snapshot" --routes "$store/routes.json"
```

Set `draft` to returned `draft.path` and `plan` to `stage.path`. Keep these references. Confirm cells, role names, both Deep angles, expected risk and actual evidence. Submit the stage **once**, wait for the barrier, then set `manifest` to returned `manifest.id` including sha256 prefix.

```bash
python3 "$dispatch" run-stage --plugin-dir "$plugin" --plan "$plan" \
  --timeout 600 --max-retries 2
python3 "$packets" collect --repo "$repo" --store "$store" --draft "$draft" --manifest "$manifest"
```

## Read the result

A manifest can be available even on nonzero exit. Collect it, preserve failed jobs and process independent successes. A settled stage or returned job is never a verdict. Use the compact outcomes and candidate table first. Inspect raw and normalized artifacts as needed for warnings, gaps, Light traces and disputes. The helpers reverify every original instead of relying on summaries. Do not read unrelated event logs into context.

Use the new `draft.path`. The default table assigns every raw finding its own publish candidate. Group only verified common causes, including every original once. Retain disputed and dropped claims with reasons. For changes write a **new** draft inside the store and update `draft`. Never edit a content-addressed object. See [finalization plan](automation.md) for complete fields, including optional [Azure](azure-description-check.md) inputs. Resolve missing evidence before validation where possible.

## Validation and report

```bash
python3 "$packets" validate --plugin-dir "$plugin" --repo "$repo" --store "$store" --draft "$draft"
```

This calls the same `review_finalize.py prepare` function and assembles only required batches. Inspect `mechanically_complete` and all gaps. For non-null `stage`, set `plan` to the new `stage.path` and dispatch once with the same scheduling options. Set `manifest` to the **validation** manifest.id. Inspect negative decisions and preserve unresolved gaps. To review outcomes first, use collect and continue with its new draft without passing that manifest again.

```bash
python3 "$dispatch" run-stage --plugin-dir "$plugin" --plan "$plan"
python3 "$packets" finish --repo "$repo" --store "$store" --draft "$draft" --manifest "$manifest"
```

If `stage` is null, skip dispatch and run finish **without** `--manifest`. Finish calls the local finalizer, rechecks the snapshot and returns `verdict`, `metrics`, a manifest and the Chinese `report.path`. Return the report unchanged. Invalid input or absent required verification means `Incomplete`. No formatter agent.

## Stage plan and recovery

`review-stage-v1` carries absolute repoPath/storePath, runId, stageId, snapshotId, snapshot descriptor, kind (primary, validation or repair) and nonempty jobs. IDs for run/stage/job are 1–96 ASCII letters, digits, underscores or hyphens, starting with an alphanumeric character. Each job carries id, agentName, description, promptPath, promptSha256, resultKind and expected. Primary also binds criteriaId, angle, assignedCells and cellInventory (content ID of the ordered cells). Keep the last prompt line as compact JSON from the packet builder with the exact identities and scope. Validator binds batchKind and requiredIds. Optional auxiliary uses the Reviewer and the separate comparison schema. All expected fields are exact nonempty string echoes. Use generated jobs as examples. CLI `--model` and `--effort` override job values, then plan values. Without a new selection, repairs preserve the previous model and effort. New jobs use the matching environment settings. Changing effort prevents result reuse.

Keep the same store and runId throughout. Follow [bounded recovery](recovery.md). Never reuse a stageId. Read existing receipts in `dispatch/<runId>/stages/<stageId>/manifest.json`. A corrected packet keeps the job ID, new bytes/hash and new stageId. Use kind repair and include the matching updated assignments in a new draft. Re-collect its manifest. Use `validate --stage-id validation-2` for corrected claims. Only identical prior successes can be reused. A job's attempt budget is shared across stages, including corrections. Replacements keep the original semantic limits and retirement history. Each call has its own concurrency limit. Prepare and finish require every registered manifest in dispatch order. A live or uncertain run retains the active lock, including after a host crash. Inspect process and attempt records before any manual recovery. Never delete a lock merely to retry.

`review-stage-result-v1` retains the frozen stage, outcomes, raw/normalized receipts, timing, requested effort, session and model observations, CLI events and diagnostics. Inspect the actual failure before repair. Automatic retries are reserved for transient failures. Unknown, cancelled and failed required work remains incomplete. An optional comparison failure is a disclosed skip.
