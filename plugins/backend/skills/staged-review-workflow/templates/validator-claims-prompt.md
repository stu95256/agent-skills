# Claims batch body

Populate only for claims; include actual finding-gate text:
```text
Inputs: {FINDING_GATE_TEXT}, {CANDIDATE_BUNDLES_AND_DISPOSITIONS},
{ORIGINAL_RAW_FINDINGS}, {PINNED_BEFORE_AFTER_CALLER_CONTRACT_VERSION_EVIDENCE}.

Try to disprove every assigned candidate, including dropped/disputed claims, using
the supplied evidence. Verify the expected contract, supported trigger/wrong
outcome, introducing change and protections; convention claims use the gate's
Low/nit applicability/equivalence exception. Do not invent requirements, demand
execution when static proof suffices, or reject conditional bugs because tests pass.
Verify original finding references against supplied raw records. For merged
candidates, check the asserted shared root cause and evidence preservation;
a merge label alone does not justify omission.

Return one finding_checks entry per assigned finding_id with exact bundle_id,
decision (confirmed/rejected/unresolved), short reason and inspected evidence_refs.
Use candidate_id as finding_id; obtain bundle_id only from the program's prepare
output. For multiple originals, return deduplication_verified=true only after
checking shared root cause and preservation of every original's evidence.
Otherwise return false and explain the unresolved merge. Do not hash, relabel
or change supplied bundles. No claim decision stands in for semantic coverage.
Rejections cite counterevidence. Missing decisive context is unresolved and also
appears in unresolved_ids. A rejected speculative claim alone is not a coverage
gap. Do not start a new bug hunt or judge unrelated coverage.
verdict_supported=false.
```
