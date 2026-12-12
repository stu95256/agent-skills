# Base64 repository transfer

This workflow packages the complete source and generated plugin layout for text-only transfer.

On Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\base64-transfer\build-transfer.ps1
```

The script writes:

- `tools/base64-transfer/agent-skills.7z`
- `tools/base64-transfer/transfer.txt`
- `tools/base64-transfer/agent-skills.7z.sha256.txt`

On Linux, place all three text/archive files in one directory, then restore and verify:

```bash
base64 --ignore-garbage --decode transfer.txt > agent-skills.7z
printf '%s  %s\n' "$(tr -d '\r\n' < agent-skills.7z.sha256.txt)" agent-skills.7z | sha256sum --check -
7z x agent-skills.7z
```

The archive contains `shared/`, `domains/`, `extensions/`, `tools/`, `scripts/`, `tests/`, `plugins/`, `README.md`, and `requirements-dev.txt`. Generated caches and `node_modules/` are excluded.
