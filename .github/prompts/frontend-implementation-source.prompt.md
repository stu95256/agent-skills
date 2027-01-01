---
description: Create a local source patch from a separately approved frontend plan
agent: agent
---

Run the controller from this agent-skills checkout. Read [the source guide](../../workflows/implementation/docs/implementation-v2/SOURCE.zh-TW.md). Keep the target checkout unchanged.

1. Locate the supplied Plan, approved design, target Git root and external policy. Never invent approval, grant extra access, select broader files or print secrets. If input is missing, ask only for the missing items.
2. Use `uv run scripts/implementation.py` for doctor and source-check. Follow the [dispatch guide](../../workflows/implementation/skills/incremental-implementation/references/implementation-v2.md) for source-check --preferences, confirmation, --settings and --remember. Ask one question at a time. Use --unattended only for an authorized automation request.
3. Follow nextAction. Explain task batches, acceptanceChecks, testStrategies, tddTasks, probes, authorized files, models, provider disclosure and costs before starting source. Resolve missing project or API evidence with the user. Never expand policy, silently change models or run worker-supplied commands.
4. For interrupted runs, use `source-resume` with the original inputs and `--root ROOT`, omitting slots and repairs. Stop on an unresolved process marker. Keep original artifacts.
5. Require deliveryStatus ready and a successful read-only patch check before reporting delivery. Include reviewHandoff for optional independent review. Never launch Branch Review.
6. Compare testStrategies with authorized checks and flag untested recommendations. Report sourceBase, integrationHead, tasks and attempts, check IDs and kinds, behaviorVerified and behaviorUnverified, omitted validation, failures and remaining risks. Run `git-status --root ROOT` through the same controller and `git -C REPO apply --check PATCH` without applying the patch. Return deliveryStatus, the patch location and digest. Do not push, publish or draft a PR.
