# Frozen source for all profiles

Use Python 3.10+ and Git. Verify the interpreter runs. If `python` is just a Windows launcher alias, use an installed interpreter such as the path returned by `uv python find --no-python-downloads`. Create one temporary store outside the checkout and Git/common directories. Run the installed staged workflow's [snapshot helper](../scripts/review_snapshot.py). Use the same `--repo <root> --store <store>` on every command.

```text
python <helper> staged --repo <root> --store <store>
python <helper> branch --repo <root> --store <store> [--source <ref>] [--target <ref>] [--fetch-remote <remote>]
python <helper> view --repo <root> --store <store> --snapshot <snapshot.id> [--path <repo-relative-path> ...]
python <helper> recheck --repo <root> --store <store> --snapshot <snapshot.id>
```

Run one capture. Keep the returned `snapshot` descriptor. Use its full `id` (sha256:…), distinct from the short `snapshot_id`. Stop on `empty`. On failure report `Incomplete` with the reason.

First run `view` without paths for Git identities, path inventory and the patch descriptor. Read its actual bytes. Then repeat `--path` to request frozen base/new blob descriptors for changed files or unchanged callers, tests and config. Read the relevant `content.path` bytes, respecting deletions and renames. Avoid loading the full snapshot JSON with its entire tree maps. Use the frozen entries for targeted lookup when a path is unknown. Missing or unreadable material scope remains a gap. No live worktree reads as substitutes.

Quick runs `recheck` directly before publishing. Deep and Light use the same check inside finalization.
