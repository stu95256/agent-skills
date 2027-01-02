# Frozen source for all profiles

Use Python 3.10+ and Git. Verify the interpreter runs. If `python` is just a Windows launcher alias, use an installed interpreter such as the path returned by `uv python find --no-python-downloads`. Resolve the installed script under the trusted absolute REVIEW_PLUGIN_DIR. Resolve the repository with Git from the explicit task path. Never infer it from the task working directory. In Multica supply source explicitly for Branch. For Staged require the expected absolute checkout root from the task, same machine and in_place for the developer's index. Pass --expected-checkout <expected-root> on capture before accepting even an empty result. Missing or mismatched checkout means Incomplete. Another worktree may review only its own index.

Reuse the settings store or create one private temporary store (mktemp -d on Linux) outside the checkout and Git/common directories. Run the installed staged workflow's [snapshot helper](../scripts/review_snapshot.py). Use the same `--repo <root> --store <store>` on every command.

```text
python <helper> staged --repo <root> --store <store>
python <helper> branch --repo <root> --store <store> [--source <ref>] [--target <ref>] [--fetch-remote <remote>]
python <helper> view --repo <root> --store <store> --snapshot <snapshot.id> [--path <repo-relative-path> ...]
python <helper> package --repo <root> --store <store> --snapshot <snapshot.id> --path apps/web/package.json --side new --name @dnd-kit/core
python <helper> recheck --repo <root> --store <store> --snapshot <snapshot.id>
```

Run one capture. Keep the returned `snapshot` descriptor. Use its full `id` (sha256:…), distinct from the short `snapshot_id`. Stop on `empty`, including lockfile-only changes. Staged and Branch exclude package-lock.json, npm-shrinkwrap.json, pnpm-lock.yaml, yarn.lock, bun.lock and bun.lockb at any depth. Never read or attach these files as context or additional evidence, even when a specialist requests them. Keep package.json in scope. On failure report `Incomplete` with the reason.

The sole metadata exception permits the package helper to parse pinned package-lock.json
in memory for one named direct dependency. Use the owning package.json and base or new.
Only the derived version record and its provenance may enter evidence. Never attach raw
lockfile bytes. A locked version does not prove runtime installation. An unknown result
cannot support a version-specific conclusion.

First run `view` without paths for Git identities, path inventory and the patch descriptor. Read its actual bytes. Then repeat `--path` to request frozen base/new blob descriptors for changed files or unchanged callers, tests and config. Read the relevant `content.path` bytes, respecting deletions and renames. Avoid loading the full snapshot JSON with its entire tree maps. Use the frozen entries for targeted lookup when a path is unknown. Missing or unreadable material scope remains a gap. No live worktree reads as substitutes.

Quick runs `recheck` directly before publishing. Deep and Light use the same check inside finalization.
