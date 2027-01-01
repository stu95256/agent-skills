# Independent review contract

Use the [runtime](runtime-and-evidence.md) once at the top level. Workers receive only assigned criteria, scope and evidence. Preserve the chosen profile for the entire snapshot. Explicit Quick uses its own [procedure](quick.md) and cannot produce a formal verdict.

## Selection and coverage

Select [code-review-and-quality](../../code-review-and-quality/SKILL.md) once across all changed paths, including deletions, renames, config and in-scope lockfiles. Exclude JavaScript package manager lockfiles at every depth. Inspect every changed hunk. Route specialists only for distinct failure questions supported by the [changed behavior](skill-routing.md). Group related files under the same question. A dependency name, extension or preferred style alone never triggers another seat. Use exact installed criteria or inject just the applicable reviewed rules, never implementation steps.

Record each required (skill, path/hunk) cell before dispatch. Include missing assignments with zero seats. If missing routing prevents identifying a skill, record its changed path and reason in `required_gaps`. Cover cross-domain contracts on both sides with pinned callers and one baseline. A host lacking either routing table or required named workers must keep the uncovered scope explicit. Informational limits cannot replace required gaps.

| Profile | Independent primary reviewers per cell | Semantic coverage |
|---|---|---|
| 2 (default), 4 or 8 | Selected count with distinct angles | Every cell |
| 輕量 (explicit `light` or `輕量`) | One | High-risk and split/replaced scope |

Use high risk for changed authorization or tenant boundaries, sensitive data, irreversible writes, migrations, duplicate side effects, shared API compatibility and material concurrency risks. Include uncertain material scope. Group routine work separately. Every security worker is high risk. Keep seats blind. Shards, retries, validators and consensus never add independent seats. Only full inspection counts. Unsupported material binaries remain gaps. Irrelevant assets may have justified metadata-only coverage.

## Findings and verdict

Apply the [finding gate](finding-gate.md). Trace the same concrete input before and after, then try to disprove each regression. Prioritize demonstrable impact. Preserve disagreement. Zero findings is valid after complete inspection. No test-count or coverage advice. Never claim unseen visuals, tests or integration passed.

Every original finding maps once to a candidate, including drops, disputes and prior completed attempts. Require an independent claim decision for every candidate in both profiles. A merge needs verified common cause and preserved evidence. Publish all confirmed findings. Rejected speculation alone creates no gap.

The [finalizer](automation.md) determines the verdict. Missing or invalid evidence, unresolved decisions, stale identities or required coverage gaps mean `Incomplete`, retaining confirmed findings. Otherwise blocking high/critical defects mean `Request changes`, other findings mean `Comment`, and a complete clean run means `Approve`. A waiver never converts a failed gate to approval. Missing optional Azure evidence alone does not block review.
