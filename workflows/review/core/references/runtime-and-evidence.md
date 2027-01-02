# Review runtime and evidence transport

Coordinator procedure for both modes. Read once. The [contract](review-contract.md) owns acceptance; [automation](automation.md) owns executable inputs/outputs. Read [recovery](recovery.md) only on failure and [Azure comparison](azure-description-check.md) only when identifiable remote inputs/tools exist. Keep these protocols out of primary prompts.

## Host and preparation

Run the coordinator at the top level; no nested dispatch or simulated personas. A delegated coordinator returns `needs_parent_dispatch`. Use the [stage input/result contract](batch-dispatch.md) for required capabilities, model inputs and submission. Other harnesses require [compatibility guidance](vscode-copilot-compatibility.md#review-tool-boundary).

Resolve repository root and select Python before evidence-store setup. Run `review_snapshot.py staged` or `branch` using [automation](automation.md). It captures identities, patch, before/after blobs and index/tree metadata, checking staged consistency itself. Freeze required Skill criteria up front. Primary workers can discover pinned callers, configuration and dependencies during review. Keep explicit context for known shared inputs. Missing required automation means `Incomplete`; do not replace program checks with a model opinion.

Before dispatch, persist assignments and semantic-repair budgets. Reserve one evidence repair, one split generation per original lineage and one corrected-draft cycle per validator pass under finite total caps. These budgets govern changed review inputs and adjudication. A lower user cap never silently lowers coverage.

## Capture and handoff

Create a run-scoped temporary store outside the reviewed checkout and Git/common directories. Persist frozen source, packets, ledgers and drafts there; append versions with predecessor references. Keep returned artifacts unchanged. Workers remain read-only.

Use [review_evidence.py](../scripts/review_evidence.py) for additional pinned evidence and frozen criteria:
```text
<python> <skill>/scripts/review_evidence.py capture-git --repo <repo> --store <store> -- <allowed-git-args>
<python> <skill>/scripts/review_evidence.py put --repo <repo> --store <store> --kind <kind> --source <file>
```
Use the returned artifact descriptors and capture receipts. Select additional context from the fixed snapshot identities. A failed capture is not valid source evidence; missing decisive context remains a review gap.

Before handoff, supply readable source/raw artifacts, receipts and provenance. A hash/ID/summary alone is insufficient. Reuse captured evidence and assess its relevance and completeness for the assigned review question.

Packets bind protocol v3, packet/snapshot/scope, Git identities, seat/batch IDs, exact criteria, cells and source manifest. Each cell names its changed path and evidence IDs, including the patch and supplied pinned evidence. Retain both versions in the snapshot. Baseline cells must collectively cover every hunk, including when split across packets. Freeze actual Skill criteria and bind each assignment's `criteria_id`. Dispatch records snapshotCalls per attempt. Collection adds the returned evidence IDs without changing initial cells. Finalization replays successful requests against the pinned trees and binds discoveries to coverage by seat. Preserve these records when resuming a draft. The program generates coverage input and claim bundle IDs. Keep repair history in coordinator records.

## Validate returned evidence

Require one complete JSON result; one full JSON fence/BOM/outer whitespace is allowed. The parser verifies lossless normalization and optional persisted normalized records. Never repair malformed records, fill absent fields or rewrite artifacts. Invalid required evidence remains a gap; optional counts/markers are not required.

Run [review_preflight.py](../scripts/review_preflight.py) with [its adapter](preflight-input.md). It owns strict JSON, identity/scope, raw/normalized fidelity, evidence references, per-cell counts and raw finding inventory, including empty lists. Reuse its report until inputs change. Agents do not repeat these checks. Mechanical success does not prove criteria inspection, independence or claim truth; semantic coverage still inspects original raw/source bytes.

## Parallel reviewers and stage aggregation

Prepare initial primary packets, including both angles for every selected Skill/scope, and submit one primary stage plan. Wait for its returned manifest before aggregating results.

Read outcomes under the [stage result contract](batch-dispatch.md#read-the-result). Inspect blocked/degraded reviews and negative validator decisions for semantic repair.

After the primary barrier, aggregate root causes into a candidate table retaining every original `(raw_id, finding_id)` pair, evidence and reasoned drop/dispute dispositions. The program checks complete mapping. Every candidate, including speculative drops, receives a claim decision; multiple originals require semantic deduplication verification. Keep reviewers blind. Settle optional Azure outcomes or record a reasoned skip before finalization. Auxiliary results never fill primary seats.

## Validator batches

Run `review_finalize.py prepare` with [the automation plan](automation.md) to verify source/criteria, raw results, baseline paths and mappings, and generate immutable coverage/claim inputs. Use [packet assembly](../templates/validator-prompt.md):
- **Coverage:** assess whether actual review content/source/criteria support claimed inspection and independent assignments. Do not recount IDs/quorum, compare normalization or inventory findings. Echo generated `coverage_input_id` as `input_id`.
- **Claims:** test every candidate, including drops/disputes and root-cause merges, on exact generated bundle IDs. Return `deduplication_verified=true` only after checking all merged originals. Group claims by validator budget and keep each original bundle intact. No candidates means no claim calls.

Coverage and claims share one validation stage; read outcomes after its barrier. There is no final-manifest agent stage.

The finalizer checks expected identities, required-ID partitions, inspected artifacts, source receipts and exact bundles. Partial batches do not decide outside their scope. It reconciles every original pair/disposition and confirmed claim publication. Failed/missing siblings remain gaps. Agents cannot override failed mechanical gates.

Preserve child identities. Reuse coverage only for unchanged `coverage_input_id` and claims only for exact unchanged bundles. After changes rerun prepare/affected semantic validation within [recovery limits](recovery.md), then rerun the local finalizer. No formatter or JSON-repair agent.

Run `review_finalize.py finalize` after required/auxiliary outcomes settle. It rechecks staged HEAD/index immediately before publication (branch checks only pinned object availability), determines verdict priority and renders confirmed fields verbatim. Keep the artifact immutable. Translate only the user-facing prose into Traditional Chinese (Taiwan, zh-TW) per the [final report template](../templates/final-report.md). Finding changes require new bundles/affected validation. Keep artifacts through reporting.
