# Mechanical preflight input

Coordinator only, when using [review_preflight.py](../scripts/review_preflight.py). It reads files and prints JSON; it does not execute Git, write files or validate claim truth. Run with the selected Python interpreter:

```text
<python> <skill>/scripts/review_preflight.py --plan <external-store>/preflight-plan.json
```

The adapter is coordinator-owned, not additional worker output requirements:

```json
{
  "snapshot_id": "snapshot-1",
  "git_identities": {"source_sha": "pinned-source-sha"},
  "evidence_ids": ["verified-source-1"],
  "required_cells": [{"cell_id": "baseline:file:hunk", "skill_used": "code-review-and-quality"}],
  "assignments": [{
    "seat_id": "seat-a", "reviewer_id": "reviewer-a",
    "packet_id": "packet-a", "scope_id": "scope-a",
    "skill_used": "code-review-and-quality", "skill_path": "/installed/skill/SKILL.md",
    "assigned_cells": ["baseline:file:hunk"],
    "raw_path": "objects/exact-returned-output", "raw_sha256": "receipt-sha256", "raw_size": 123
  }]
}
```

Supply actual snapshot/identities, paths and receipt hash/byte length; relative raw paths resolve against the plan. List all required cells for the audited group, their selected Skill, and one chosen returned result per unique active seat/reviewer. Count each seat once. The example omits `profile`, so Deep requires two independent eligible seats per cell. Light needs one. For `"profile":"light"` set each assignment’s `risk` to `routine` or `high` and require its [primary inspection traces](../templates/subagent-prompt.md). Evidence IDs must be coordinator-verified; newly returned evidence must be captured before acceptance.

Retain split/replaced parent assignments with `"retired": {"reason": "<actual recovery reason>", "replacement_seat_ids": ["<active replacement seat IDs>"]}`. Replacements must use the same Skill and together cover the parent's assigned cells. Retired records remain visible but are ineligible for coverage and excluded from the all-active-assignments completion gate. Their reviewer IDs do not create active seats; active reviewer IDs must still be unique. Finalization verifies their submitted artifacts and retains previously completed findings for claim validation. See [bounded recovery](recovery.md) for repair limits.

When the dispatcher provides normalized output, include `normalized_path`, `normalized_sha256`, `normalized_size` from its descriptor. The program independently parses raw bytes and compares normalized `record`, transformation log and `raw_ref`; missing/changed data is not repaired. Finalization requires these returned fields and absolute paths, plus the [automation plan](automation.md)'s `criteria_id`, per-cell `path` and `evidence_ids`.

Use returned raw artifact paths/receipts. The report carries hashes, parsed records, checks, cell counts and `raw_finding_inventory=[{raw_id, finding_ids}]`, including empty arrays. Keep it separate from raw artifacts. Agents inspect original raw/source only for semantic coverage and claims; they do not regenerate inventories or recount cells. Exit 0 means mechanical completeness, 1 gaps, 2 invalid input; none means approval. Finalization additionally validates full finding fields, source receipts, stage outcomes and mapping; semantic truth and independence remain agent duties.
