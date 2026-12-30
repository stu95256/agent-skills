---
description: Create a local source patch from a separately approved frontend plan
agent: agent
---

Run the controller from this agent-skills checkout. Read [the source guide](../../workflows/implementation/docs/implementation-v2/SOURCE.zh-TW.md). Keep the target checkout unchanged.

1. Locate the supplied Plan, approved design, target Git root and external policy. Never invent approval, grant extra access, select broader files or print secrets. If input is missing, ask only for the missing items.
2. Run `uv run scripts/implementation.py doctor --repo REPO` and `uv run scripts/implementation.py source-check PLAN --repo REPO --design DESIGN --policy POLICY` using properly quoted paths. Stop on failure. Explain dependency batches, authorized files, role choices, required checks, source disclosure and possible costs. Compare the inventory against approved conventions. Report missing API patterns, conflicting lockfiles, test data or checks with options before execution.
3. For authorized execution, check `runtime --models` with the trusted standalone executable. Use only authorized BYOK IDs and policy efforts supported by those IDs. Missing efforts use default. If a change is requested, obtain an updated approved policy before execution. Run the same command as step 2 with `source` and add `--model IMPLEMENTER --verifier-model VERIFIER --reviewer-model REVIEWER --repairs COUNT` and the matching `--cli` if needed. Do not run additional editing agents or commands from worker responses.
4. For interrupted runs, use `source-resume` with the original inputs and `--root ROOT`, omitting slots and repairs. Stop on an unresolved process marker. Keep original artifacts.
5. For completed source work with authorized branchScopes, run `source-review --root ROOT --policy POLICY` and the same CLI. If an independent Deep finalization plan already exists for the exact snapshot use `source-accept --root ROOT --review-plan FILE`. A completed source run alone leaves delivery pending. Never silently retry a rejected review.
6. Report sourceBase, integrationHead, tasks and attempts, check IDs and kinds, omitted validation, failures and remaining risks. Run `git-status --root ROOT` through the same controller and `git -C REPO apply --check PATCH` without applying the patch. Return deliveryStatus, the patch location and digest. Do not push, publish or draft a PR.
