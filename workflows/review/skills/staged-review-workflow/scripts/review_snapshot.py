#!/usr/bin/env python3
"""Capture/recheck staged or pinned branch snapshots without model calls."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from review_evidence import EvidenceError, EvidenceStore, canonical_json, digest, git_argv, run_git
from review_preflight import load_object
from review_packages import package_bytes


class SnapshotError(EvidenceError):
    pass


class Capture:
    def __init__(self, store: EvidenceStore):
        self.store = store
        self.receipts: list[dict[str, Any]] = []

    def git(self, *args: str, allowed: tuple[int, ...] = (0,)) -> bytes:
        result = self.store.capture_git(list(args))
        self.receipts.append(result["receipt"])
        receipt = load_object(self.store.verify_descriptor(result["receipt"]).decode("utf-8"))
        if receipt["origin"]["exit_code"] not in allowed:
            raise SnapshotError(f"Git capture failed: {list(args)}; receipt={result['receipt']['id']}")
        return self.store.verify_descriptor(result["objects"]["stdout"])

    def resolve(self, ref: str) -> str:
        if not ref or ref.startswith("-") or "\0" in ref:
            raise SnapshotError("invalid ref")
        return self.git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip().decode("ascii")

    def head(self) -> str:
        raw = self.git("rev-parse", "--verify", "--quiet", "HEAD^{commit}", allowed=(0, 1))
        if raw.strip():
            return raw.strip().decode("ascii")
        # A failed commit lookup alone is not proof of an unborn repository.
        symbolic = self.git("symbolic-ref", "--quiet", "HEAD").strip().decode("utf-8")
        if not symbolic.startswith("refs/heads/"):
            raise SnapshotError("cannot establish unborn HEAD")
        existing = self.git("rev-parse", "--verify", "--quiet", symbolic, allowed=(0, 1))
        if existing.strip():
            raise SnapshotError("HEAD exists but is not an accessible commit")
        return "unborn:" + symbolic


def entries(raw: bytes, index: bool) -> dict[str, dict[str, str]]:
    result = {}
    for row in raw.split(b"\0"):
        if not row:
            continue
        meta, path = row.split(b"\t", 1)
        mode, second, third = meta.decode("ascii").split(" ")
        if index and third != "0":
            raise SnapshotError("unresolved index stages")
        result[path.decode("utf-8")] = {"mode": mode, "blob": second if index else third}
    return result


def changed_paths(raw: bytes) -> list[dict[str, Any]]:
    fields = raw.split(b"\0")
    if fields[-1] != b"":
        raise SnapshotError("name-status is not NUL terminated")
    fields.pop()
    result = []
    while fields:
        status = fields.pop(0).decode("ascii")
        old = fields.pop(0).decode("utf-8")
        new = fields.pop(0).decode("utf-8") if status[0] in "RC" else old
        result.append({"status": status, "old_path": old, "path": new})
    return result


def framed_hash(parts: list[bytes]) -> str:
    return digest(b"".join(len(part).to_bytes(8, "big") + part for part in parts))


SNAPSHOT_ID_LENGTH = 16


def patch_blobs_match(patch: bytes, changed: list[dict[str, Any]], old: dict, new: dict) -> bool:
    # Every textual/binary patch index line must name a captured old/new blob.
    pairs = {(old.get(f["old_path"], {}).get("blob"), new.get(f["path"], {}).get("blob")) for f in changed}
    for before, after in re.findall(rb"^index ([0-9a-f]+)\.\.([0-9a-f]+)(?: |$)", patch, re.M):
        a = None if set(before) == {48} else before.decode("ascii")
        b = None if set(after) == {48} else after.decode("ascii")
        if (a, b) not in pairs:
            return False
    return True


# Filter before Git generates patches, stats or rename candidates.
JS_LOCKFILES = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb")
DIFF_SCOPE = ("--", *(f":(top,exclude,glob)**/{name}" for name in JS_LOCKFILES))


def branch_contribution(base_sha, source_sha, names, old, new):
    # A reverted branch still needs log inspection. A lockfile-only delta does not.
    return bool(names) or (base_sha != source_sha and old == new)


def capture_snapshot(store: EvidenceStore, mode: str, source: str | None = None,
                     target: str = "master", fetch_remote: str | None = None) -> dict[str, Any]:
    cap = Capture(store)
    if mode == "staged":
        if source or fetch_remote:
            raise SnapshotError("source/fetch options apply only to branch mode")
        for attempt in range(2):
            head = cap.head()
            manifest = cap.git("ls-files", "--stage", "-z")
            new = entries(manifest, True)
            base = [] if head.startswith("unborn:") else [head]
            patch = cap.git("diff", "--cached", "--find-renames", "--full-index", "--binary", *base, *DIFF_SCOPE)
            names = cap.git("diff", "--cached", "--find-renames", "--name-status", "-z", *base, *DIFF_SCOPE)
            stat = cap.git("diff", "--cached", "--stat", *base, *DIFF_SCOPE)
            check = cap.git("diff", "--cached", "--check", *base, *DIFF_SCOPE, allowed=(0, 1, 2, 3))
            if head == cap.head() and manifest == cap.git("ls-files", "--stage", "-z"):
                break
            if attempt:
                raise SnapshotError("HEAD/index changed during both capture attempts")
        old = entries(cap.git("ls-tree", "-r", "-z", head), False) if base else {}
        identities = {"head": head, "index_sha256": digest(manifest)}
        identity_bytes = [head.encode("utf-8"), manifest, patch]
        refs = {}
        freshness = "not-applicable"
        has_contribution = bool(names)
    elif mode == "branch":
        if source is None:
            source = cap.git("symbolic-ref", "--quiet", "--short", "HEAD").strip().decode("utf-8")
        source_sha = cap.resolve(source)
        freshness = "deliberately-pinned" if re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}|refs/tags/.+", target) else "unverified"
        if fetch_remote:
            if freshness == "deliberately-pinned" or target.startswith("-"):
                raise SnapshotError("fetch requires a named target branch")
            branch = target.removeprefix("refs/heads/")
            if branch.startswith("refs/") or ":" in branch or not branch:
                raise SnapshotError("fetch target must be an explicit branch, not a refspec")
            # Remote URLs and transport diagnostics can contain credentials.
            if run_git(store.repo, ["remote", "get-url", fetch_remote])[1].returncode:
                raise SnapshotError("unknown fetch remote")
            # Explicit mode-specific exception; capture-git itself stays read-only.
            argv = git_argv(store.repo, ["rev-parse", "--show-toplevel"])
            argv = argv[:-2] + ["fetch", "--no-tags", "--", fetch_remote, branch]
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
            env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
            fetched = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, env=env, check=False)
            receipt = store.receipt("target-fetch", {}, {"argv": argv, "exit_code": fetched.returncode})
            cap.receipts.append(receipt["receipt"])
            if fetched.returncode:
                raise SnapshotError("explicit target fetch failed")
            target_sha = cap.resolve("FETCH_HEAD")
            freshness = "fetched"
        else:
            target_sha = cap.resolve(target)
            if freshness == "unverified":
                tag = cap.git("rev-parse", "--verify", "--quiet", "--end-of-options", "refs/tags/" + target + "^{commit}", allowed=(0, 1))
                if tag.strip().decode("ascii") == target_sha:
                    freshness = "deliberately-pinned"
        bases = cap.git("merge-base", "--all", target_sha, source_sha).splitlines()
        if len(bases) != 1:
            raise SnapshotError("exactly one merge base is required")
        base_sha = bases[0].decode("ascii")
        identities = {"source_sha": source_sha, "target_sha": target_sha, "merge_base_sha": base_sha}
        patch = cap.git("diff", "--find-renames", "--full-index", "--binary", base_sha, source_sha, *DIFF_SCOPE)
        names = cap.git("diff", "--find-renames", "--name-status", "-z", base_sha, source_sha, *DIFF_SCOPE)
        stat = cap.git("diff", "--stat", base_sha, source_sha, *DIFF_SCOPE)
        check = cap.git("diff", "--check", base_sha, source_sha, *DIFF_SCOPE, allowed=(0, 1, 2, 3))
        cap.git("log", "--reverse", "--format=%H%x09%s", base_sha + ".." + source_sha)
        cap.git("log", "--reverse", "--format=%H%x09%s", base_sha + ".." + target_sha)
        old = entries(cap.git("ls-tree", "-r", "-z", base_sha), False)
        new = entries(cap.git("ls-tree", "-r", "-z", source_sha), False)
        identity_bytes = [canonical_json(identities), patch]
        refs = {"source": source, "target": target}
        has_contribution = branch_contribution(base_sha, source_sha, names, old, new)
    else:
        raise SnapshotError("unknown review mode")
    changed = changed_paths(names)
    if not patch_blobs_match(patch, changed, old, new):
        raise SnapshotError("patch blobs do not match captured base/index objects")
    for file in changed:
        for side, path, tree in (("base", file["old_path"], old), ("new", file["path"], new)):
            item = tree.get(path)
            file[side] = item
            if item and item["mode"] != "160000":
                content = cap.git("cat-file", "blob", item["blob"])
                file[side] = {**item, "content": store.publish(content)}
    # Keep all tree/index metadata for deterministic context blob selection.
    state = "ready" if has_contribution else "empty"
    return {"schema": "review-snapshot-v1", "mode": mode, "repo": str(store.repo),
            "checkout_git_dir": str(store.boundaries[1]),
            "state": state, "has_contribution": has_contribution,
            "snapshot_id": framed_hash(identity_bytes)[:SNAPSHOT_ID_LENGTH], "git_identities": identities,
            "refs": refs, "target_freshness": freshness, "files": changed,
            "base_entries": old, "new_entries": new, "captures": cap.receipts,
            "patch": store.publish(patch), "name_status": store.publish(names),
            "stat": store.publish(stat), "diff_check": store.publish(check)}


def verify_snapshot(store: EvidenceStore, ref: dict[str, Any]) -> dict[str, Any]:
    snapshot = load_object(store.verify_descriptor(ref).decode("utf-8"))
    if snapshot.get("schema") != "review-snapshot-v1" or snapshot.get("repo") != str(store.repo):
        raise SnapshotError("snapshot schema/repository mismatch")
    if snapshot.get("checkout_git_dir", str(store.boundaries[1])) != str(store.boundaries[1]):
        raise SnapshotError("checkout Git directory differs from capture")
    if snapshot.get("state") not in {"ready", "empty"}:
        raise SnapshotError("snapshot is not ready")
    captures = []
    for receipt in snapshot["captures"]:
        payload = load_object(store.verify_descriptor(receipt).decode("utf-8"))
        store.verify_receipt(payload)
        if payload.get("repo") != str(store.repo):
            raise SnapshotError("capture receipt repository differs")
        captures.append(payload)
    def captured(args: list[str], allowed: tuple[int, ...] = (0,)) -> bytes:
        matches = [p for p in captures if p["origin"].get("git_args") == args and p["origin"].get("exit_code") in allowed]
        if not matches:
            raise SnapshotError(f"missing successful capture: {args}")
        return store.verify_descriptor(matches[-1]["objects"]["stdout"])
    identities = snapshot["git_identities"]
    patch = store.verify_descriptor(snapshot["patch"])
    if snapshot["mode"] == "staged":
        head = identities["head"]
        manifest = captured(["ls-files", "--stage", "-z"])
        if digest(manifest) != identities["index_sha256"]:
            raise SnapshotError("index identity differs from captured bytes")
        base = [] if head.startswith("unborn:") else [head]
        old = entries(captured(["ls-tree", "-r", "-z", head]), False) if base else {}
        new = entries(manifest, True)
        if base:
            if captured(["rev-parse", "--verify", "--quiet", "HEAD^{commit}"]).strip().decode("ascii") != head:
                raise SnapshotError("HEAD differs from captured identity")
        elif captured(["symbolic-ref", "--quiet", "HEAD"]).strip().decode("utf-8") != head.removeprefix("unborn:"):
            raise SnapshotError("unborn HEAD marker differs")
        diff_args = ["--cached"]
        identity_bytes = [head.encode("utf-8"), manifest, patch]
    elif snapshot["mode"] == "branch":
        base_sha, source_sha = identities["merge_base_sha"], identities["source_sha"]
        if captured(["merge-base", "--all", identities["target_sha"], source_sha]).splitlines() != [base_sha.encode("ascii")]:
            raise SnapshotError("merge base differs from capture")
        old = entries(captured(["ls-tree", "-r", "-z", base_sha]), False)
        new = entries(captured(["ls-tree", "-r", "-z", source_sha]), False)
        base = [base_sha, source_sha]
        diff_args = []
        identity_bytes = [canonical_json(identities), patch]
    else:
        raise SnapshotError("invalid snapshot mode")
    full_snapshot_id = framed_hash(identity_bytes)
    if (snapshot["snapshot_id"] not in {full_snapshot_id, full_snapshot_id[:SNAPSHOT_ID_LENGTH]}
            or snapshot["base_entries"] != old or snapshot["new_entries"] != new
            or patch != captured(["diff", *diff_args, "--find-renames", "--full-index", "--binary", *base, *DIFF_SCOPE])):
        raise SnapshotError("snapshot identity/source differs from captured bytes")
    names = captured(["diff", *diff_args, "--find-renames", "--name-status", "-z", *base, *DIFF_SCOPE])
    if names != store.verify_descriptor(snapshot["name_status"]):
        raise SnapshotError("changed paths differ from capture")
    for key, flag in (("stat", "--stat"), ("diff_check", "--check")):
        if store.verify_descriptor(snapshot[key]) != captured(["diff", *diff_args, flag, *base, *DIFF_SCOPE], (0, 1, 2, 3) if key == "diff_check" else (0,)):
            raise SnapshotError("diff metadata differs from capture")
    contribution = bool(names) if snapshot["mode"] == "staged" else branch_contribution(
        base_sha, source_sha, names, old, new)
    if snapshot.get("has_contribution") != contribution or snapshot["state"] != ("ready" if contribution else "empty"):
        raise SnapshotError("contribution state differs from captured identities")
    if changed_paths(names) != [{k: f[k] for k in ("status", "old_path", "path")} for f in snapshot["files"]]:
        raise SnapshotError("snapshot file inventory differs from captured paths")
    for key in ("patch", "name_status", "stat", "diff_check"):
        store.verify_descriptor(snapshot[key])
    for file in snapshot["files"]:
        for side in ("base", "new"):
            entry = (old if side == "base" else new).get(file["old_path"] if side == "base" else file["path"])
            if (None if file[side] is None else {k: file[side][k] for k in ("mode", "blob")}) != entry:
                raise SnapshotError("file blob metadata differs from captured tree/index")
            if file[side] and "content" in file[side]:
                data = store.verify_descriptor(file[side]["content"])
                algorithm = "sha1" if len(file[side]["blob"]) == 40 else "sha256"
                actual = hashlib.new(algorithm, b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
                if actual != file[side]["blob"]:
                    raise SnapshotError("source bytes do not match Git blob identity")
            elif entry and entry["mode"] != "160000":
                raise SnapshotError("missing captured source blob")
    return snapshot


def recheck(store: EvidenceStore, snapshot: dict[str, Any]) -> bool:
    if snapshot["repo"] != str(store.repo):
        raise SnapshotError("snapshot repository mismatch")
    if snapshot["mode"] == "branch":
        # Deliberately do not resolve moving refs or fetch again.
        cap = Capture(store)
        return all(cap.git("cat-file", "-t", sha).strip() == b"commit" for sha in snapshot["git_identities"].values())
    cap = Capture(store)
    return (cap.head() == snapshot["git_identities"]["head"]
            and digest(cap.git("ls-files", "--stage", "-z")) == snapshot["git_identities"]["index_sha256"])


def view(store: EvidenceStore, snapshot: dict[str, Any], paths: list[str]) -> dict[str, Any]:
    """Keep full tree maps and receipts out of the reviewer's context window."""
    result = {k: snapshot[k] for k in ("snapshot_id", "mode", "state", "git_identities", "target_freshness")}
    if not paths:
        result.update(patch=snapshot["patch"], files=[
            {k: f[k] for k in ("status", "old_path", "path")} for f in snapshot["files"]
        ])
        return result
    changed = {f["path"]: f for f in snapshot["files"]}
    files = []
    cap = Capture(store)
    blobs = {}
    for path in dict.fromkeys(paths):
        if path.rsplit("/", 1)[-1] in JS_LOCKFILES:
            raise SnapshotError(f"lockfile excluded from review context: {path}")
        if path in changed:
            files.append(changed[path])
            continue
        # Unchanged caller/config paths must use frozen IDs even if HEAD or
        # the index moved. Never resolve them against a live working file.
        item = {"path": path}
        for side in ("base", "new"):
            entry = snapshot[side + "_entries"].get(path)
            item[side] = entry
            if entry and entry["mode"] != "160000":
                oid = entry["blob"]
                if oid not in blobs:
                    data = cap.git("cat-file", "blob", oid)
                    blobs[oid] = {"content": store.publish(data), "receipt": cap.receipts[-1]}
                item[side] = {**entry, **blobs[oid]}
        if not item["base"] and not item["new"]:
            raise SnapshotError(f"path absent from both pinned trees: {path}")
        files.append(item)
    return {**result, "files": files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("staged", "branch", "view", "recheck", "package"))
    parser.add_argument("--name", help="Direct npm dependency for package")
    parser.add_argument("--side", choices=("base", "new"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--expected-checkout", type=Path, help="required task checkout root, independent of cwd")
    parser.add_argument("--source")
    parser.add_argument("--target", default="master")
    parser.add_argument("--fetch-remote")
    parser.add_argument("--snapshot", help="Capture's snapshot.id or a JSON descriptor file")
    parser.add_argument("--path", action="append", default=[], help="Return frozen descriptors for a changed or context path")
    options = parser.parse_args(argv)
    try:
        store = EvidenceStore(options.repo, options.store)
        if options.expected_checkout is not None and (
                not options.expected_checkout.is_absolute() or options.expected_checkout.resolve(strict=True) != store.repo):
            raise SnapshotError("wrong checkout for requested task, cannot inspect another worktree index")
        if options.path and options.command not in ("view", "package"):
            raise SnapshotError("--path applies only to view or package")
        if options.command != "package" and (options.name or options.side):
            raise SnapshotError("--side and --name apply only to package")
        if options.command in ("view", "recheck", "package"):
            if options.snapshot is None:
                raise SnapshotError("--snapshot is required")
            if options.snapshot.startswith("sha256:"):
                ref = store.descriptor(store.get(options.snapshot))
            else:
                ref = load_object(Path(options.snapshot).read_text(encoding="utf-8-sig"))
            snapshot = verify_snapshot(store, ref)
            if options.command == "package":
                if len(options.path) != 1 or not options.name or not options.side:
                    raise SnapshotError("package requires --path package.json, --name and --side")
                query = dict(path=options.path[0], name=options.name, side=options.side)
                raw = package_bytes(store, snapshot, query, {})
                result = dict(metadata=load_object(raw.decode()), evidence=store.publish(raw))
                code = 0
            elif options.command == "view":
                result = view(store, snapshot, options.path)
                code = 0
            else:
                valid = recheck(store, snapshot)
                result = {"snapshot_id": snapshot["snapshot_id"], "valid": valid}
                code = 0 if valid else 1
        else:
            snapshot = capture_snapshot(store, options.command, options.source, options.target, options.fetch_remote)
            result = {"snapshot": store.publish(canonical_json(snapshot)), "snapshot_id": snapshot["snapshot_id"], "state": snapshot["state"]}
            code = 0
        sys.stdout.buffer.write(canonical_json(result))
        return code
    except (OSError, ValueError, KeyError, IndexError) as exc:
        sys.stdout.buffer.write(canonical_json({"verdict": "Incomplete", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
