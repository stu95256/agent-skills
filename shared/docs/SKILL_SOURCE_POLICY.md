# Skill Source and Update Policy

1. Each domain owns its upstream pinning metadata in `domains/<domain>/sources.json`. This includes enabled workflow skills by default. Workflows with `"catalog": "shared"` in their `workflow.json` use the shared catalog. Maintained cross-domain adaptations record upstream pins and licenses in the [shared catalog](../CURATED.md) instead.
2. Run `python scripts/sync_sources.py check --plugin <domain>` for local metadata and presence; use `sync --plugin <domain> --check` to fetch and compare primary upstream pins. Review additional retained sources manually.
3. Scan third-party skills with `skill-scanner` before accepting an update.
4. Review license, commit, path and local adaptations together.
5. Generate `SKILLS_MANIFEST.md` with `python scripts/sync_sources.py manifest --plugin <domain>`.
6. Rebuild and validate every affected plugin.
