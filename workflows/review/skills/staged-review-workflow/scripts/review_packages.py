"""Project one npm dependency from verified snapshot entries without storing lockfile bytes."""
import re

from review_evidence import EvidenceError, canonical_json, run_git
from review_preflight import load_object


def _document(repo, entry, cache):
    if not entry or entry["mode"] not in ("100644", "100755"):
        return None
    oid = entry["blob"]
    if oid not in cache:
        # capture_git would publish the entire stdout, including URLs and unrelated packages.
        _, result = run_git(repo, ["cat-file", "blob", oid])
        if result.returncode:
            raise EvidenceError("frozen npm metadata blob unavailable")
        try:
            cache[oid] = load_object(result.stdout.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            cache[oid] = None
    return cache[oid]


def _declaration(package, name):
    for field in ("optionalDependencies", "dependencies", "devDependencies", "peerDependencies"):
        values = package.get(field)
        if isinstance(values, dict) and name in values:
            return values[name]
    return None


def package_bytes(store, snapshot, query, cache):
    """Resolve direct npm dependencies using the nearest lock and Node lookup order."""
    path, side, name = query["path"], query["side"], query["name"]
    if (side not in ("base", "new") or not isinstance(name, str) or len(name) > 214
            or not re.fullmatch(r"(?:@[a-zA-Z0-9_-][\w.-]*/)?[a-zA-Z0-9_-][\w.-]*", name, re.ASCII)):
        raise EvidenceError("expected base/new and an npm package name")
    if (not isinstance(path, str) or "\\" in path or path.split("/")[-1] != "package.json"
            or any(p in ("", ".", "..", "node_modules") for p in path.split("/"))):
        raise EvidenceError("expected a repository-relative package.json path")
    entries = snapshot[side + "_entries"]
    manifest = entries.get(path)
    result = dict(kind="review-npm-v1", snapshot_id=snapshot["snapshot_id"], side=side,
                  path=path, name=name, manifest_blob=manifest and manifest["blob"], status="unknown")

    def unknown(reason):
        return canonical_json(dict(result, reason=reason))

    package = _document(store.repo, manifest, cache)
    if package is None:
        return unknown("missing or invalid manifest")
    declared = _declaration(package, name)
    if not isinstance(declared, str) or not re.fullmatch(r"[0-9.xX*~^<>= |+-]{1,128}", declared):
        return unknown("missing or unsupported direct dependency range")
    result["declared"] = declared
    dirs = path.split("/")[:-1]
    for depth in range(len(dirs), -1, -1):
        root = dirs[:depth]
        if "/".join(root + ["npm-shrinkwrap.json"]) in entries:
            return unknown("npm shrinkwrap takes precedence")
        lock_path = "/".join(root + ["package-lock.json"])
        if lock_path in entries:
            break
    else:
        return unknown("no ancestor package-lock.json")
    entry = entries[lock_path]
    result.update(lock_path=lock_path, lock_blob=entry["blob"])
    lock = _document(store.repo, entry, cache)
    if (not lock or lock.get("lockfileVersion") not in (2, 3)
            or not isinstance(lock.get("packages"), dict)):
        return unknown("invalid or unsupported npm lockfile")
    packages = lock["packages"]
    workspace = dirs[depth:]
    owner = packages.get("/".join(workspace))
    if not isinstance(owner, dict) or _declaration(owner, name) != declared:
        return unknown("lockfile declaration missing or inconsistent with manifest")
    for level in range(len(workspace), -1, -1):
        key = "/".join(workspace[:level] + ["node_modules", name])
        if key not in packages:
            continue
        item = packages[key]
        if not isinstance(item, dict) or item.get("link") or item.get("name", name) != name:
            return unknown("unsupported package entry or link")
        version = item.get("version")
        if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[\w.-]+)?(?:\+[\w.-]+)?", version, re.ASCII):
            return unknown("invalid locked version")
        return canonical_json(dict(result, status="locked", version=version,
                                   install_path="/".join(root + [key])))
    return unknown("no matching installation in lockfile")
