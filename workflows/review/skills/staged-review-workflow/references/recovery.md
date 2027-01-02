# Bounded recovery

Coordinator only; consult when returned results require semantic repair. Use the repair budgets declared before dispatch. Recovery never changes snapshot, quorum, independence or raw-evidence requirements.

| Failure class | Allowed action per original seat/batch lineage |
|---|---|
| Primary status outside the enum, inconsistent scope or missing reason | Dispatch preserves raw evidence and retries once within the shared job budget. If still invalid, leave the seat incomplete. Never map aliases or retry again for formatting. |
| Missing pinned context/criteria, incomplete inspected cells or inaccessible handoff | One evidence repair and at most one redispatch of affected work; retain unrelated successes |
| Returned evidence cannot cover its assignment within context/output limits | One split/replan generation into complete bounded groups; preserve full quorum/required IDs |
| Conflicting returned identities | Quarantine the result; never count its coverage/findings |
| Corrupt frozen source/packet bytes, foreign evidence or changed snapshot | Block and verify origins. Changed snapshot requires a new run |
| Required execution result is failed/cancelled/unknown or unavailable | Record the coverage gap and continue independent work; unresolved required work means `Incomplete` |

Classify returned `blocked`/`degraded` reviews and negative validator decisions by actual cause before evidence repair/adjudication. A valid completed zero-finding result needs no additional work. Do not guess missing content or use a formatter worker to invent it. Keep the same run/job ID through evidence corrections to retain assignment lineage; submit changed inputs in a new stage.

Shards/replacements inherit consumed semantic-repair budgets and split depth under the coordinator's finite lineage caps. Retire parent partial coverage rather than count parent plus children: retain its assignment with the [automation plan](automation.md)'s `retired` reason and active replacement seat IDs covering the full parent scope. Log evidence gaps, repair decisions, lineage and accepted raw/normalized references. Keep returned artifacts unchanged. Exhausted required semantic repair means `Incomplete`.

One separately budgeted corrected-candidate cycle is allowed per logical validator pass. Changed finding fields/disposition/evidence invalidate affected claim bundles; changed accepted seat inputs invalidate the coverage input ID. Rerun local `review_finalize.py prepare`, revalidate affected semantic work, then rerun `finalize` locally. Reuse only unchanged identities. Deterministic file/schema/hash/mapping errors need no repair/formatter agent. Further unresolved semantic correction or exhausted cap means `Incomplete`.

An optional Azure worker's final failure is a disclosed skip. No additional confirmation is needed for authorized read-only evidence repair or temporary evidence bookkeeping. Read outcomes and evidence through the returned manifest references.
