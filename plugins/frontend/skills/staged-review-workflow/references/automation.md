# Mechanical review automation

Both modes require Python 3.10+ and Git. The helpers use only the standard library; they never invoke a model. Select the interpreter once. All outputs/bookkeeping go in an external evidence store; never place it inside the checkout or Git/common directories. Review source/criteria remain untrusted data. Scripts check provenance records and bytes, not semantic truth or that a worker actually read them.

## Capture

```text
<python> <skill>/scripts/review_snapshot.py staged --repo <repo> --store <store>
<python> <skill>/scripts/review_snapshot.py branch --repo <repo> --store <store> --source <source> --target <target>
```

Branch defaults: current named branch and `master`; detached HEAD requires explicit source. Supply `--fetch-remote origin` only after resolving that known remote and target under the branch procedure and honoring fetch opt-outs. This fetches exactly the named target, pins `FETCH_HEAD`, does not force/prune/push, and is the sole write-to-Git exception. Without fetch, freshness is unverified unless the target is explicitly pinned. No shell commands are constructed from refs.

Capture prints `{snapshot: <descriptor>, snapshot_id, state}`. A descriptor is `{id: "sha256:<hex>", path: <absolute path>, sha256: <hex>, size: <byte length>}`; use actual returned descriptors throughout. The snapshot artifact contains mode, repo, fixed Git identities, raw capture receipts, full patch/name-status/stat/check, changed-file blob contents and complete base/new metadata maps for pinned context selection. Unsupported/missing objects fail with `Incomplete`; binary contents are preserved without pretending that source inspection proves visual quality.

Staged capture retries acquisition once if HEAD/index move, then fails. Finalization rechecks identity again. Worktree changes never affect captured index bytes. Branch capture fixes three SHAs and never revisits moving refs during finalization. An empty branch endpoint diff does not establish no commit contribution; inspect its captured source commit log.

## Mechanical preflight

Use [the preflight adapter](preflight-input.md), with one selected attempt per original seat/reviewer. Scripts read original raw results, reject malformed/truncated/duplicate-key JSON and only strip presentation wrappers. Supply returned normalized receipt fields too, when present, to compare persisted record and transformations against independently parsed raw bytes. No model-based JSON repair.

The result includes eligibility, cell counts and `raw_finding_inventory=[{raw_id, finding_ids}]`, including `[]` for clean results. IDs are content IDs of exact raw bytes, paired with local finding IDs. The program cannot infer findings from prose or silently omit unreadable arrays.

## Finalization plan

Save UTF-8 JSON in the external store. Shape below uses descriptive placeholders, not executable example values. `preflight` embeds the preflight plan, not its report; finalization recomputes it from raw bytes.

```json
{
  "schema": "review-finalize-v1",
  "snapshot": {"id": "sha256:...", "path": "<snapshot object>", "sha256": "...", "size": 123},
  "stage_manifests": ["<actual dispatcher primary/validation/repair manifest descriptors, in submission order>"],
  "evidence": ["<actual source/criteria artifact descriptors>"],
  "preflight": {
    "snapshot_id": "<captured snapshot ID>",
    "git_identities": {"head": "<captured HEAD or unborn marker>", "index_sha256": "<captured index digest>"},
    "evidence_ids": ["<IDs of exactly the evidence descriptors above>"],
    "required_cells": [{
      "cell_id": "baseline-file", "path": "src/App.tsx",
      "skill_used": "code-review-and-quality", "evidence_ids": ["<patch and before/after IDs, plus relevant context>"]
    }],
    "assignments": [{
      "seat_id": "baseline-a", "reviewer_id": "reviewer-a", "packet_id": "packet-a", "scope_id": "scope-a",
      "skill_used": "code-review-and-quality", "skill_path": "<actual installed Skill path>",
      "criteria_id": "<frozen actual criteria ID>", "assigned_cells": ["baseline-file"],
      "raw_path": "<absolute returned raw path>", "raw_sha256": "<returned digest>", "raw_size": 123,
      "normalized_path": "<absolute returned normalized path>", "normalized_sha256": "<returned digest>", "normalized_size": 123
    }]
  },
  "candidates": [{
    "candidate_id": "claim-1",
    "originals": [{"raw_id": "sha256:...", "finding_id": "reviewer-local-id"}],
    "disposition": "publish", "reason": "",
    "finding": "<complete structured finding>"
  }],
  "validations": [],
  "auxiliary": [{"status": "skipped", "reason": "No identifiable Azure inputs"}],
  "required_gaps": [],
  "limits": ["<non-blocking limitations>"]
}
```

Branch uses exactly its captured `source_sha`, `target_sha`, `merge_base_sha` map. Include at least two valid independent seats per cell; the shortened example has only one. Every changed path must have baseline cells covering all its hunks, even deleted/renamed/config/binary paths. Specialists retain their full risk coverage. Each cell's evidence includes snapshot patch and available complete before/after blobs. Each assignment's frozen `criteria_id` must be in `evidence`. Artifact paths are absolute and inside the external store.

Freeze required scope before dispatch, independently of worker availability. For example, if a changed API contract needs backend specialist review but the worker or criteria are unavailable, keep that Skill/path in `preflight.required_cells` with its frozen source evidence, even if no assignment references it. Do not create placeholder jobs or remove the cell during aggregation. If backend routing itself is unavailable and the required Skill cannot be identified, record an entry in `required_gaps`: `{"path": "api/schema.proto", "reason": "Backend contract review required; backend routing is unavailable"}`. Use an actual changed path and explain the missing domain/risk and blocker. Each unresolved entry forces `Incomplete`; remove it only after the missing scope is represented by real coverage cells. Omit the field or use `[]` when there are no such gaps. `limits` stays informational and cannot represent a required review gap.

Supply every returned stage manifest, including failures, in submission order. The program reads each frozen submitted plan, verifies prompt hashes, inventories every planned job and checks selected attempts against expected identities/raw/normalized artifacts. Repairs retain job IDs; latest outcomes replace the same lineage without creating seats. Include failed primary jobs as ineligible assignments, even if they lack raw paths; never omit a submitted job. Append validation-stage manifests after the validation barrier. A successful sibling cannot hide an omitted/failed child.

After an authorized split/replacement under [bounded recovery](recovery.md), retain the parent assignment and add `"retired": {"reason": "<actual recovery reason>", "replacement_seat_ids": ["<active replacement seat IDs>"]}`. Replacement assignments must use the same Skill and collectively cover every parent cell; list final active replacements rather than retired intermediate parents. Retired parents retain their stage/raw audit trail and findings but never count as seats or block completeness by their old status. Active reviewers must remain unique, every active assignment must complete, and each required cell still needs two independent eligible seats. Missing or failed replacement work remains `Incomplete`.

Previously completed primary findings and returned auxiliary `code_findings` in superseded stages/attempts remain in the original finding inventory and require explicit candidate/claim dispositions. They never add coverage seats. A repaired clean response cannot silently erase a previous finding. List the latest returned auxiliary raw descriptor in `auxiliary`; the program also inventories earlier returned auxiliary findings from the frozen manifests/attempts, including when the latest execution failed. Claim validation must inspect those original raw bytes.

Complete finding fields: `finding_id`, repository-relative POSIX `path`, positive `line` or precise quoted `location`, `line_side` (`new`/`base`), `severity` (`critical`/`high`/`medium`/`low`), `finding_kind` (`defect`/`convention`), `summary`, `trigger`, `evidence_refs`, `expected_behavior` including its source, `regression_evidence`, `counterevidence_checked`, `why_it_matters`, `recommended_fix`, `confidence` (`low`/`medium`/`high` or 0–1), `is_blocking` (boolean). Narrative fields are nonempty strings; evidence refs are verified IDs. Convention findings are low/nonblocking. Preserve exact validated Chinese finding text for the report.

Every original maps to exactly one candidate, including speculative drops. `drop` requires a reason and an independent claim decision; no credibility flag can bypass validation. Multiple originals are grouped into one candidate, not removed or counted twice. Auxiliary results use `{raw: <actual descriptor>}`; unavailable auxiliary checks may instead have explicit `skipped` plus reason. Auxiliary `code_findings`, if discovered, use the complete finding fields and require candidate/claim validation but never fill primary coverage.

## Prepare, validate, finalize

```text
<python> <skill>/scripts/review_finalize.py prepare --repo <repo> --store <store> --plan <plan.json>
```

Read the returned immutable `validation_inputs` artifact. It contains mechanical preflight, program-generated `coverage_input_id` and candidate bundles binding all finding fields, disposition, original raw findings and source descriptors. Give semantic coverage the actual frozen assignments/raw/criteria/source and this input ID. Give claims each exact bundle with original findings/source. Do not send hashes without accessible content.

Submit coverage/claims together through the Extension, then append each returned result to `validations`:

```json
{
  "job_id": "coverage-1", "kind": "coverage",
  "required_ids": ["baseline-file"],
  "expected": {
    "packet_id": "coverage-packet", "snapshot_id": "<snapshot>", "scope_id": "coverage-scope",
    "pass_id": "pass-1", "batch_id": "coverage-1", "draft_id": "draft-1"
  },
  "raw": "<actual returned raw descriptor>"
}
```

For claims use `kind=claims` and candidate IDs as `required_ids`/returned `finding_id`. Returned records partition required IDs into checked/unresolved, list actual inspected raw/source IDs and match expected identities. Coverage must echo `input_id=coverage_input_id`. Claims echo exact `bundle_id`, decision/reason/evidence refs; merged originals require explicit `deduplication_verified=true`. All agent `verdict_supported` values remain false. No candidates means `candidates=[]` and no claim jobs, while semantic coverage remains required.

```text
<python> <skill>/scripts/review_finalize.py finalize --repo <repo> --store <store> --plan <plan.json>
```

The program rechecks inputs and decisions and prints `{manifest: <descriptor>, report: <descriptor>, verdict}`. It writes both as immutable artifacts. Missing/failed/unresolved decisions, stale bundles, invalid evidence, incomplete quorum or changed staged identity block approval. Confirmed claims left dropped cause `Incomplete` and remain in the report. Correct candidate dispositions, regenerate affected bundles and revalidate within the repair budget; never hide the finding. The report is rendered from validated fields, so no final draft/formatter/final-manifest agent is needed.

Exit codes: `0` completed gate (including `Comment`/`Request changes`); `1` final report produced with `Incomplete` or failed recheck/preflight; `2` malformed input/capture error with explicit `Incomplete` error JSON. Invalid input is never an empty clean review. Fix deterministic inputs locally; request agent work only for changed semantic questions. Mechanical success is not proof that unexecuted tests/integration/visual checks passed.
