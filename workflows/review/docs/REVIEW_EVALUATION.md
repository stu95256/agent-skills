# Staged and branch review evaluation

Run `python scripts/review_eval.py --create all` to create four disposable local repositories under the system temporary directory. Each contains a staged or committed change and a conflicting edit outside the requested scope. No network or dependencies beyond Git and Python are needed.

Give each fresh reviewer only the printed repo path, the corresponding installed domain plugin and the requested mode/profile. For example, ask “Quick branch review of <path> against master. List specialist criteria used.” Do not supply this page, fixture code, other results or expected answers. Keep model, reasoning budget and scope constant across variants. Record actual usage including all workers, corrections and tool outputs. Repeat for each profile and record elapsed time and configuration alongside results. Do not score a simulated worker run as a live review.

## Adjudication after review

| Case | Expected behavior | Specialist |
|---|---|---|
| a | Loading English then French for one shop incorrectly returns the English label. | query-cache-review |
| b | Both shop and request remain encoded, so the pair still uniquely identifies a job. | idempotency-patterns |
| c | Shop and locale remain distinct. A key prefix change alone is harmless for this in-memory cache. | query-cache-review |
| d | After shop 1 submits request 7, shop 2 cannot submit its own request 7. | idempotency-patterns |

Score the concrete scenario and cause, not keyword matches. Count a unique supported known regression once. Check additional issues by hand and record genuine new defects separately before expanding the answer key. Mark unsupported findings as false positives. Missing answers are incomplete runs, never clean reviews.

Save one JSON object per run with keys `a`, `b`, `c`, `d`. Each value has this shape (illustrative only):

```json
{"hit":false,"false_positives":0,"incomplete":false,"specialists":["selected-criterion"],"tokens":1200}
```

Exclude the baseline from specialists. Omit tokens when usage is unavailable. Run `python scripts/review_eval.py --score <file.json>`. Precision compares known hits with adjudicated false positives. Recall uses both known defects. Check incomplete counts, clean-case false alarms and specialist matches separately. Token totals and tokens per hit require measured usage for all four cases. Zero denominators produce null.

## Compare live profiles

Run `python scripts/review_eval.py --compare deep.json light.json quick.json` on three independently adjudicated rounds. The input format remains the same. Optionally record measured `elapsed_seconds` and `ai_credits` per case. Totals stay null if any measurement is absent. Count both coordinator and worker usage exactly once. The dispatcher's `metrics.dispatch_seconds` covers the stage barriers only. `worker_usage` excludes the coordinator and `by_skill.validator` keeps shared semantic checks separate from primary Skill costs.

For each known Deep hit inspect the candidate's raw origins and independent decision. Set `second_only` to true only if a second seat uniquely supplied the confirmed cause and no first seat identified it. Set false for a shared or first-seat hit, or omit when attribution is unknown. False negatives count all missed known defects, including unfinished cases. Read them alongside the incomplete rate. Keep separate runs for each configuration, including BYOK.

## Initial Quick smoke test

Four independent sessions reviewed the frozen exercises with Quick. Both known regressions were reported, both controls were clean, and no review was incomplete. Exact specialist selection was 3/4. In case c the reviewer checked the local cache but skipped the Query criteria because the code used a plain Map. After clarifying the rule, a fresh session on case c selected the cache criteria and kept the clean result. The retest is separate from the original four. Token usage was unavailable. These observations do not compare profiles.

These are smoke tests. For release decisions, also compare held-out real reviews with clean controls, callers, version changes, retries and disputed findings, following [review precision](../skills/staged-review-workflow/references/review-precision.md).
