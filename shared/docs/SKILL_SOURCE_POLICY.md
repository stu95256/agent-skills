# Skill Source and Update Policy

## Before adding a skill or agent

1. Name a concrete failure and reproduce it with the existing workflow. Check the installed skills and routing first.
2. Prefer a small change to the relevant skill. Put occasional instructions in a reference loaded only for that case.
3. Put deterministic checks, permissions and sequencing in the controller. Keep product decisions with the user.
4. Compare against the original workflow on the same cases, models and inputs. Include a negative control. Record quality, false positives, tool calls, latency and token cost when available. Mark unmeasured effects explicitly.
5. Only add a skill for a remaining, repeatable gap. Only split out an agent when independent context or permissions justify the dispatch cost. Keep changes conditional and remove redundant steps when the baseline performs equally well.

See the [three-workflow comparison](research/FRONTEND_WORKFLOW_SKILL_RESEARCH.zh-TW.md) for examples.

## Source maintenance

1. Each domain owns its upstream pinning metadata in `domains/<domain>/sources.json`. This includes enabled workflow skills by default. Workflows with `"catalog": "shared"` in their `workflow.json` use the shared catalog. Maintained cross-domain adaptations record upstream pins and licenses in the [shared catalog](../CURATED.md) instead.
2. Run `python scripts/sync_sources.py check --plugin <domain>` for local metadata and presence; use `sync --plugin <domain> --check` to fetch and compare primary upstream pins. Review additional retained sources manually.
3. Scan third-party skills with `skill-scanner` before accepting an update.
4. Review license, commit, path and local adaptations together.
5. Generate `SKILLS_MANIFEST.md` with `python scripts/sync_sources.py manifest --plugin <domain>`.
6. Rebuild and validate every affected plugin.
