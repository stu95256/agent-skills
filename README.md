# agent-skills

This repository produces two independent VS Code Agent Plugins:

- `plugins/frontend/` - frontend skills, agents and instructions
- `plugins/backend/` - backend shared review workflows and backend agents

Shared project-curated content is vendored into each plugin at build time. The plugins do not share runtime files.

## Repository layout

```text
shared/                  project-curated skills, agents, instructions and review core
domains/frontend/        frontend skills, config, overlays, docs and sources
domains/backend/         backend config, skeleton and domain profile
extensions/review-dispatcher/
tools/skillkit/
tools/base64-transfer/
scripts/
tests/
plugins/                 generated plugin output
```

`plugins/` is generated. Edit `shared/` and `domains/<domain>/`, then rebuild.

## Quick start

```powershell
python -m pip install -r requirements-dev.txt
python scripts/build.py --plugin all
python scripts/validate.py --plugin all
python -m unittest discover -v -s tests
```

Build or validate one plugin:

```powershell
python scripts/build.py --plugin frontend
python scripts/validate.py --plugin backend
```

Install a plugin through VS Code:

1. Run **Chat: Open Customizations**.
2. Open **Plugins**.
3. Use **Install Plugin from Source**.
4. Select `plugins/frontend` or `plugins/backend`.

Do not copy plugins into `~/.copilot` or install them as a second personal customization catalog.

## Review Dispatcher

Staged and branch review workflows use [extensions/review-dispatcher](./extensions/review-dispatcher/README.md).

The shared tool ID is `agent-skills.review-dispatcher/{environment,runStage}`. It is optional for plugin installation but required for staged/branch review.

## Sources and manifests

- [前端技能維護指南（專案版本、工具限制與離線文件）](./FRONTEND_SKILL_MAINTENANCE.md)
- Frontend upstream pins: [domains/frontend/sources.json](./domains/frontend/sources.json)
- General update policy: [shared/docs/SKILL_SOURCE_POLICY.md](./shared/docs/SKILL_SOURCE_POLICY.md)
- Project-curated registry: [shared/CURATED.md](./shared/CURATED.md)

```powershell
python scripts/sync_sources.py check --plugin frontend
python scripts/sync_sources.py sync --plugin frontend --check
python scripts/sync_sources.py manifest --plugin frontend
python scripts/sync_sources.py check --plugin backend
```

`check` validates local metadata and file presence only. `sync` (or `check --remote`) fetches the primary pinned revisions into temporary repositories and prints differences without changing local skills. Records listing additional retained sources require separate manual review. Run the scanner and follow the source policy before accepting changes.

## Base64 transfer

Use [tools/base64-transfer](./tools/base64-transfer/README.md) to package the repository for text-only transfer.

Never store API keys, access tokens, cookies, passwords or credentials in skills, manifests, examples or validation output.
