# Extension stage input and result

Both review modes require the installed Review Dispatcher tools and named workers in VS Code Local. Missing required capability means `Incomplete`. See the [Extension setup guide](https://github.com/stu95256/agent-skills/blob/main/extensions/review-dispatcher/README.md) when installation is needed.

## Prepare once

Call `agent-skills.review-dispatcher/environment` (`reviewDispatcher_environment`) to check required capabilities, configured settings and available model names. Inspection workers use their installed agent configuration; do not duplicate reviewer model names in skills or plans. Validator jobs require the intended exact `Model Name (vendor)` in `plan.model` or `reviewDispatcher.model`. These values do not override inspection workers. Ask only if a required validator selection cannot be determined from the current request/configuration.

The coordinator captures source/criteria and assembles complete prompts as usual. Create its evidence store outside the resolved checkout and Git/common directories, and put each UTF-8 prompt plus the stage plan inside that store. Compute the prompt SHA-256 over the exact saved bytes. Never pass reviewer content as a filesystem path without its actual readable frozen evidence.

## Stage plan

Create one JSON plan with this shape (replace sample paths/identities and the example SHA with actual values):

```json
{
  "schema": "review-stage-v1",
  "repoPath": "/work/project",
  "storePath": "/tmp/review-run",
  "runId": "review-20261128-01",
  "stageId": "primary",
  "snapshotId": "captured-snapshot-id",
  "kind": "primary",
  "jobs": [{
    "id": "baseline-a",
    "agentName": "Frontend Reviewer",
    "description": "Review baseline correctness",
    "promptPath": "/tmp/review-run/baseline-a.txt",
    "promptSha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "resultKind": "primary",
    "expected": {
      "packet_id": "baseline-a-packet",
      "snapshot_id": "captured-snapshot-id",
      "scope_id": "baseline-scope",
      "reviewer_id": "baseline-a-reviewer",
      "skill_used": "code-review-and-quality",
      "skill_path": "/installed/skills/code-review-and-quality/SKILL.md"
    }
  }]
}
```

`jobs` contains all required independent seats. Workflow stage kinds are `primary`, `validation`, `repair`; do not submit `final-manifest` jobs. Final reconciliation is [local automation](automation.md). Result kinds remain `primary`, `validator`, `auxiliary`. Jobs bind packet/snapshot/scope; primary also binds reviewer/Skill; validators bind pass/batch/draft. Add generated coverage `input_id` to `expected`. Auxiliary uses its separate contract. Inspection-only plans need no model field.

IDs use 1–96 ASCII letters/digits/underscores/hyphens, starting with a letter or digit. Keep the same `runId` for the pinned snapshot and unique `stageId` for each logical stage. Keep a job's ID through evidence corrections to retain assignment lineage. Only new independent seats get distinct job IDs. A run ID cannot be reused for a different repository/snapshot.

## Invoke and wait

Call `agent-skills.review-dispatcher/runStage` (`reviewDispatcher_runStage`) exactly once with:

```json
{"planPath": "/tmp/review-run/primary-plan.json"}
```

Submit the plan once and wait for the tool response. The Extension owns worker execution. Do not replay the call while it is pending or to retrieve its results.

Primary and semantic validation are separate stages. After primary aggregation run `review_finalize.py prepare`; coverage/claims share one validation stage. After corrections/auxiliary outcomes settle, run `review_finalize.py finalize` locally. The Extension retains the legacy stage enum for old plans; these workflows never use a final-manifest worker. Inspect blocked/degraded reviews or `valid=false` for bounded semantic repair.

## Read the result

The tool returns `runId`, `stageId`, `state`, a `manifest` descriptor (`path`, `id`, `sha256`, `size`) and a read instruction. Retrieve/verify the manifest first, then each per-job result and its raw/normalized artifacts in bounded chunks. For large manifests, read slices of `jobs`.

The manifest records every job, including failed/cancelled/unknown jobs, counts and the frozen plan reference. A `returned` response still requires the contract's evidence, coverage and validator gates before approval. Never exclude final failures from quorum, reporting or validator inputs.

Use returned artifact paths and SHA-256/byte-length descriptors rather than reconstructing internal file locations. Normalized objects contain `record`, `transformations`, `raw_ref`. Keep returned artifacts unchanged and accessible through reporting/validation.

## Missing and failed results

Missing required capabilities or invalid plan inputs mean `Incomplete`. If the tool fails without a manifest, inspect its error and any supplied artifact references, then report the gap. Do not infer success or resubmit the same stage to recover a missing result.

Failed/cancelled/unknown jobs are ineligible for completed coverage. Required unresolved work means `Incomplete`, retaining confirmed findings. An optional auxiliary failure is a disclosed skip.
