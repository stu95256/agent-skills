# Validator packet assembly

Coordinator only. Send the populated common envelope below plus **one** batch body:
- [Coverage](validator-coverage-prompt.md): semantic support for claimed inspection, criteria use and independent assignments.
- [Claims](validator-claims-prompt.md): existing candidate proof; also inject [the finding gate](../references/finding-gate.md).

The program handles mechanical preflight, raw finding inventory and final-manifest
reconciliation. Never dispatch a final-manifest validator or JSON formatter.

Do not send the other batch bodies, full routing/runtime/recovery documents or unrelated source. Each packet remains self-contained with actual applicable contract rules, readable required artifacts and assignment data.

```text
Audit only this assigned batch using supplied frozen bytes. Do not execute Git,
fetch, edit, delegate, ask the user or start a primary bug hunt.
Identity: {PACKET_ID}, {SNAPSHOT_ID}, {SCOPE_ID}, {GIT_IDENTITIES},
          {PASS_ID}, {BATCH_ID}, {DRAFT_ID}
Batch kind: {BATCH_KIND}
Required decision IDs: {REQUIRED_IDS}
Required raw/source artifact IDs and readable contents/receipts: {ARTIFACTS}
Applicable boundary/coverage/verdict rules: {APPLICABLE_RULES}
Batch-specific input and instructions: {SELECTED_BATCH_BODY}

Return compact JSON with matching packet_id, snapshot_id, scope_id, pass_id,
batch_id, draft_id; valid; checked_ids; unresolved_ids; inspected_raw_ids;
inspected_evidence_ids; finding_checks; errors; missing_evidence; verdict_supported.
checked_ids/unresolved_ids partition required_ids without foreign/duplicate IDs.
Coverage echoes the program-generated input_id. Claims use program-generated
bundle_id and evidence_refs in each finding_checks entry.
List only artifacts actually inspected. Missing content requests identify exact
origin/path/symbol. valid=false for gaps/contract errors. Optional counts/end
markers are diagnostics. verdict_supported=false for every agent result.
Keep reasons short; do not echo inputs or rewrite the report. Pending work outside
this batch is neither a local gap nor evidence of whole-run completion.
```
