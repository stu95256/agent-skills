# Semantic coverage batch

Populate only for coverage:
```text
Inputs: {ASSIGNMENTS_AND_SCOPE}, {COMPLETE_ACCEPTED_RAW_OUTPUTS},
{ACTUAL_CRITERIA_AND_PINNED_SOURCE}, {MECHANICAL_PREFLIGHT_REPORT},
{PROGRAM_GENERATED_COVERAGE_INPUT_ID}.

For every assigned cell, assess whether actual review content and supplied
criteria/source support full inspection. Check inappropriate metadata-only
coverage, missing relevant contracts and distinct independent assignments.
For retired parents, inspect the recorded recovery reason and active replacements
for complete scope and independence; parent and replacement are not extra seats.
A skill_read flag, reviewed_scope list or clean result alone is not proof.
Do not demand positive findings from clean code. Inspect original review/source
bytes for semantic scope and criteria judgments; a preflight report cannot
replace that inspection.

The program owns strict JSON, raw/normalized fidelity, identity checks, finding
inventory and seat counting. Do not repeat them or emit a competing inventory.
Identify exact missing origins/paths when decisive context is unavailable.

Return input_id={PROGRAM_GENERATED_COVERAGE_INPUT_ID}. Report affected cell IDs
and concrete semantic gaps. checked_ids/unresolved_ids partition assigned cells.
Do not validate claim truth or a global verdict. Unresolved active failures remain
explicit gaps; no raw_finding_inventory or per-cell recount is needed.
finding_checks=[]; verdict_supported=false.
```
