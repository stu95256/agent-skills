# Advanced review recovery and manual plans

Use [capture](capture.md). Run the following scripts with Python 3.10+ from the installed staged workflow. Keep original artifacts in the external store. The helpers verify the records, not the truth of a finding.

## Finalization plan

Save UTF-8 JSON. Replace placeholders with actual descriptors and identities. Freeze cells before dispatch, then fill returned artifacts. Default to Deep. A minimal two-seat Deep plan follows.

```json
{
  "schema": "review-finalize-v1",
  "snapshot": "<capture.snapshot descriptor>",
  "stage_manifests": ["<returned manifest descriptor for each stage, in order>"],
  "evidence": ["<each unique patch, blob, context and criteria descriptor>"],
  "preflight": {
    "profile": "deep",
    "snapshot_id": "<short ID>",
    "git_identities": "<exact captured identity map>",
    "evidence_ids": ["<all IDs from evidence>"],
    "required_cells": [{
      "cell_id": "file1", "path": "src/App.tsx",
      "skill_used": "code-review-and-quality",
      "evidence_ids": ["<patch ID>", "<base blob content ID>", "<new blob content ID>"]
    }],
    "assignments": [{
      "seat_id": "baseline-a", "reviewer_id": "reviewer-a", "packet_id": "packet-a",
      "scope_id": "scope-a",
      "skill_used": "code-review-and-quality", "skill_path": "<installed criteria path>",
      "criteria_id": "<frozen criteria ID>", "assigned_cells": ["file1"],
      "raw_path": "<absolute>", "raw_sha256": "<digest>", "raw_size": 123,
      "normalized_path": "<absolute>", "normalized_sha256": "<digest>", "normalized_size": 123
    }, {
      "seat_id": "baseline-b", "reviewer_id": "reviewer-b", "packet_id": "packet-b",
      "scope_id": "scope-b",
      "skill_used": "code-review-and-quality", "skill_path": "<installed criteria path>",
      "criteria_id": "<frozen criteria ID>", "assigned_cells": ["file1"],
      "raw_path": "<absolute>", "raw_sha256": "<digest>", "raw_size": 123,
      "normalized_path": "<absolute>", "normalized_sha256": "<digest>", "normalized_size": 123
    }]
  },
  "candidates": [], "validations": [], "required_gaps": [], "limits": [],
  "auxiliary": [{"status": "skipped", "reason": "No identifiable Azure input"}]
}
```

- **Deep:** set `preflight.profile=deep` (also used when absent). Two independent seats per cell with distinct angles and full semantic coverage. For 4 or 8 use profile string `"4"` or `"8"` and require that many independent seats with distinct angles per cell and full semantic coverage. Never use Quick as a plan profile.
- **Light (輕量):** only for explicit `light` or `輕量` requests, set `preflight.profile=light`. Each assignment's `risk` follows the [contract](review-contract.md#selection-and-coverage). Bind `review_profile=light` and matching `risk` in the [job's expected identities](batch-dispatch.md) and raw result. Require a concrete `inspections` trace per reviewed cell.
- Each file requires baseline coverage of every hunk. Include every affected skill's cells even if unassigned. Each scoped_diff cell names the frozen patch and the supplied context IDs. The finalizer checks the exact assigned diff and complete hunk coverage. Legacy cells still require both available blob IDs. Record missing unidentifiable work as `{"path":"<changed path>","reason":"<specific blocker>"}` in `required_gaps`. Use `limits` for informational strings only.
- Each assignment binds one exact Skill or injected criteria and a frozen `criteria_id`. Use job ID as `seat_id`. Retain failures even without raw paths. Use the latest attempt of each job and all submitted stage manifests. Raw and normalized paths are absolute inside the store. Never edit, truncate or reconstruct a response. Inspect original source and raw bytes.
- After [recovery](recovery.md) retain the parent with `"retired":{"reason":"<why>","replacement_seat_ids":["<active ID>"]}`. Active replacements collectively cover the same skill and scope. Retired parents retain findings and never count toward quorum. Replacements do not lower the profile threshold.
- Every returned auxiliary outcome uses `{"raw":"<descriptor>"}` or an explicit skip reason. Auxiliary `code_findings` and prior completed attempts remain in the inventory.

## Prepare, validate, finalize

For each candidate add `{"candidate_id":"c1","originals":[{"raw_id":"sha256:…","finding_id":"f1"}],"disposition":"publish","reason":"","finding":"<complete finding object>"}`. Use the [primary schema](../templates/subagent-prompt.md). Map every original once, including superseded results and disagreements. Drops require `disposition=drop`, a reason and independent validation. Merged originals require semantic verification of common cause and evidence preservation.

```text
python <skill>/scripts/review_finalize.py prepare --repo <repo> --store <store> --plan <plan.json>
python <skill>/scripts/review_finalize.py finalize --repo <repo> --store <store> --plan <plan.json>
```

Between commands inspect `mechanically_complete` and the immutable `validation_inputs` artifact (preflight, coverage hash and claim bundles). Dispatch only nonempty `coverage_ids` and `claim_ids` per [runtime](runtime-and-evidence.md). Append the returned manifest and one entry per submitted validator to `validations`:

```json
{
  "job_id": "coverage-1", "kind": "coverage", "required_ids": ["file1"],
  "expected": {
    "packet_id": "coverage-packet", "snapshot_id": "<snapshot>", "scope_id": "coverage-scope",
    "pass_id": "pass-1", "batch_id": "coverage-1", "draft_id": "draft-1",
    "input_id": "<coverage_input_id>"
  },
  "raw": "<actual returned raw descriptor>"
}
```

Copy exact submitted `expected` fields. Claims use `kind=claims`, candidate IDs and no coverage `input_id`. Every decision must match its bundle. Reconcile dispositions and revalidate changed inputs within the repair budget. Missing jobs, evidence, unresolved decisions, dropped confirmed claims, stale snapshots and incomplete coverage block approval. Finalization publishes immutable manifest and report descriptors. Exit 0 means the gate completed, 1 means incomplete and 2 means invalid input or capture failure. Retain confirmed findings and report required gaps.

## Manual stages

For exceptional auxiliary work or repairs use `review_packets.py plan`, `review_dispatch.py run-stage`, `review_packets.py collect`, `validate` and `finish` as needed. Check each command's `--help`. Carry the confirmed scheduling from the draft to each manual stage. Never repeat a submitted stage. Use the latest collected draft and a new stage ID for corrections.

## Stage plan and recovery

`review-stage-v1` carries absolute repoPath/storePath, runId, stageId, snapshotId, snapshot descriptor, kind (primary, validation or repair) and nonempty jobs. IDs for run/stage/job are 1–96 ASCII letters, digits, underscores or hyphens, starting with an alphanumeric character. Each job carries id, agentName, description, promptPath, promptSha256, resultKind and expected. Primary also binds criteriaId, angle, assignedCells and cellInventory (content ID of the ordered cells). Keep the last prompt line as compact JSON from the packet builder with the exact identities and scope. Validator binds batchKind and requiredIds. Optional auxiliary uses the Reviewer and the separate comparison schema. All expected fields are exact nonempty string echoes. Use generated jobs as examples. CLI `--model` and `--effort` override job values, then plan values. Without a new selection, repairs preserve the previous model and effort. New jobs use the matching environment settings. Changing effort prevents result reuse.

Keep the same store and runId throughout. Follow [bounded recovery](recovery.md). Never reuse a stageId. Read existing receipts in `dispatch/<runId>/stages/<stageId>/manifest.json`. A corrected packet keeps the job ID, new bytes/hash and new stageId. Use kind repair and include the matching updated assignments in a new draft. Re-collect its manifest. Use `validate --stage-id validation-2` for corrected claims. Only identical prior successes can be reused. A job's attempt budget is shared across stages, including corrections. Replacements keep the original semantic limits and retirement history. Each call has its own concurrency limit. Prepare and finish require every registered manifest in dispatch order. A live or uncertain run retains the active lock, including after a host crash. Inspect process and attempt records before any manual recovery. Never delete a lock merely to retry.

`review-stage-result-v1` retains the frozen stage, outcomes, raw/normalized receipts, timing, requested effort, session and model observations, CLI events and diagnostics. Inspect the actual failure before repair. Dispatch automatically retries worker errors, settled timeouts and response validation failures within one budget per job. The confirmed max_retries applies to both stages and excludes the initial attempt. Response corrections use the frozen packet with a recorded instruction prefix. A rejected status may contribute findings for claim review but earns no coverage. Other rejected responses are retained only for diagnostics. Unknown, cancelled and failed required work remains incomplete. An optional comparison failure is a disclosed skip.
