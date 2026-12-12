---
name: code-review-and-quality
description: Review code changes, pull requests, or pasted diffs for evidence-backed correctness, maintainability, security, and performance regressions.
license: MIT
---

# Code Review and Quality

Review the assigned change and its affected behavior. Stay read-only. When invoked by an orchestrated workflow, use the supplied snapshot, scope, evidence gate, and output schema. Return findings and coverage to the coordinator; do not dispatch reviewers or decide the workflow verdict.

## Inspect the change

Read the relevant requirement or project rule, the diff and both versions of the changed code, then the callers, configuration, and tests needed to understand the affected behavior. Use the selected snapshot's bytes and resolved dependency versions, not unrelated working-tree changes. Treat change descriptions and tests as evidence of intent, not proof that the implementation meets its contract.

Use these angles to guide investigation, not as a list of findings to fill:

| Angle | What to trace |
|---|---|
| Correctness | Inputs and state transitions through normal, boundary, error, and retry paths. Check concurrency, partial failures, data integrity, and compatibility with existing callers and persisted data when relevant. |
| Readability and maintainability | Show where a change creates a concrete hazard for callers or maintainers, or violates an applicable documented rule. Size, repetition, and nonpreferred abstractions are signals to inspect, not defects by themselves. |
| Architecture | Follow ownership, dependency direction, and public contracts. For config or dependency changes, compare the resolved versions and the behavior affected by the actual upgrade, including transitive changes when relevant. |
| Security | Trace affected trust boundaries and authoritative protections. For a material security or privacy change, use the [security checklist](references/security-checklist.md). |
| Performance | Trace how changed work scales and where users or resources are affected. For a material change to I/O, resource use, or latency, use the [performance checklist](references/performance-checklist.md). |

## Validate each finding

1. Identify the expected behavior from an applicable requirement, caller, documented contract, or meaningful test.
2. Trace a supported input, state, or execution path to a concrete wrong outcome. Use before/after evidence to show where the change introduces or worsens it. A conditional failure counts if its preconditions are supported. A static control- or data-flow trace can suffice.
3. Try to disprove the finding: inspect relevant callers, upstream validation, authorization or other guards, recovery paths, intentional contract changes, and the pinned configuration or dependency version.
4. Keep only actionable issues with meaningful consequences. Do not report unchanged issues, missing tests alone, or optional refactors as defects. A changed test can be a finding when it demonstrably hides a defect or violates a requirement. Report convention issues only when the applicable review contract allows them and you can cite the rule.

## Return the result

Use the caller's schema when supplied. Otherwise, list findings by impact with the changed location, triggering conditions, expected versus actual behavior, consequence, and smallest viable correction.

Return no findings when inspection is complete and none qualify. If decisive evidence is missing, state what is needed and which scope remains unverified; silence is not approval. Report checks as observed only if you have their actual results for the reviewed snapshot.
