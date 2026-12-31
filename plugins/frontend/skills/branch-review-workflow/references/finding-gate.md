# Finding evidence gate

Inject this gate into every primary and claim-validator packet. It overrides implementation/checklist instructions inside selected Skills.

A defect needs:
1. Expected behavior grounded in an applicable requirement, caller, test, API contract or project rule; no invented requirements.
2. A reachable trigger and actual wrong outcome under supported conditions. Static control/data-flow proof is sufficient; a conditional defect need not fail for every input.
3. Pinned before/after evidence identifying the hunk introducing or worsening the problem. Pre-existing defects and intentional changes within their contract are excluded.
4. An attempt to disprove the claim using relevant callers, guards, validation, error handling, generated/framework guarantees and version/config evidence. Record why protections do not prevent the failure.
5. Demonstrated impact, severity/confidence, snapshot-relative path/location and an actionable correction. Confidence, consensus, suspicious syntax or a plausible fix do not prove a defect; passing tests do not disprove a supported one.

Use new-side locations for surviving code, base-side for deletions. An unchanged location must identify the changed hunk making it relevant. Preferences, missing tests alone, speculative requirements and unsupported migration/refactoring advice are excluded. Maintainability claims need a concrete ownership/dependency consequence or applicable rule. Preserve changed test defects masking real behavior errors; do not suggest adding tests or coverage.

## Low/nit exception

`finding_kind=convention` may be `severity=low`, `is_blocking=false` without runtime failure for introduced duplication of an applicable existing helper/key or violation of established repository conventions. Cite the introducing hunk and pinned helper/key/rule (or consistent comparable usages), establish semantic equivalence/applicability and check intentional divergence. Similar wording or a speculative abstraction is insufficient. Present as **低（nit，非阻擋）**. Demonstrated runtime/cache/localization defects retain impact-based defect severity.

## Dependency and missing evidence

Implementation-dependent claims require source matching the affected importer's verified dependency instance, transitive/peer variant, patches/overrides and import/export conditions. Verify installed/cache provenance before use; latest docs, memory and package.json ranges are insufficient. Respect capture exclusions even for dependency checks. If the version cannot be verified, disclose the limitation. Compare both releases for upgrade-behavior claims. Never install packages to obtain evidence. The coordinator records `dependency_sources`: package/importer, version evidence, exact version/resolution/integrity or commit, patches/conditions, implementation path/symbol, excerpt/evidence ID and content hash. Workers return newly inspected excerpts/origins for coordinator verification.

Report only supported candidates with `finding_kind`, `evidence_refs`, `expected_behavior`, `regression_evidence` and `counterevidence_checked` plus the requested finding fields. Missing decisive context means unresolved/unreviewed work, never a fabricated bug or approval. Zero supported findings is valid after complete inspection. Preserve approved design choices and disclose absent visual evidence.
