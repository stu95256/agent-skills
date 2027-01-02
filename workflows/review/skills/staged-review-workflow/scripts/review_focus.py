"""Conditional baseline prompts from the assigned patch and supplied frozen blobs only."""
from collections import defaultdict, deque
import posixpath
import re

JS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue")
IMPORT = re.compile(r"""\b(?:from\s*|(?:require|import)\s*\(?\s*)['"](\.\.?/[^'"\n]+)['"]""")
ERROR = re.compile(r"\b(?:catch|except|onError|fallback|catchError|recover|allSettled)\b|\.rejects?\b|!\w+\.ok\b")
TEST = re.compile(r"((^|/)(__tests__|tests?|specs?|__mocks__)/|[._](test|spec)[.]|Test\.\w+$|/test_)", re.I)
PUBLIC = re.compile(r"\b(?:export|public|interface|type|module\.exports)\b")
PROMPTS = {
    "silentFailure": "Compare failure, cancellation and valid empty results. Trace global handling and callers before claiming a lost error, false success or unsafe retry.",
    "testQuality": "Try the nearest wrong behavior against both assertions. Check skipped cases, circular expectations and mocks that hide it. Missing tests alone are not defects.",
    "impact": "Follow the changed contract through pinned consumers. Check guards and compatibility. Import links are leads only. Identify missing evidence instead of assuming a broken caller.",
}


def consumers(files, evidence, side, roots):
    # Keep before/after graphs independent to avoid inventing paths across versions.
    by_name = {(f.get("old_path") or f["path"]) if side == "base" else f["path"]: f
               for f in files if f.get(side)}
    reverse = defaultdict(set)
    for name, f in by_name.items():
        if not name.endswith(JS):
            continue
        for rel in IMPORT.findall(evidence.get(f[side]["id"], "")):
            stem = posixpath.normpath(posixpath.join(posixpath.dirname(name), rel))
            options = {stem} if stem in by_name else {
                base + ext for base in (stem, stem + "/index") for ext in JS}
            if stem.endswith(".js") and stem not in by_name:
                options.update(stem[:-3] + ext for ext in (".ts", ".tsx"))
            matches = options.intersection(by_name)
            if len(matches) == 1:
                reverse[matches.pop()].add(name)
    todo = deque(sorted(name for name, f in by_name.items() if f["path"] in roots))
    seen = set(todo)
    edges = []
    while todo:
        target = todo.popleft()
        for caller in sorted(reverse[target]):
            if len(edges) == 24:
                return dict(edges=edges, truncated=True)
            edges.append([target, caller])
            if caller not in seen:
                seen.add(caller)
                todo.append(caller)
    return dict(edges=edges, truncated=False)


def focus(source, paths, store=None):
    patch = source["evidence"][source["patch_id"]]
    parts = re.split(r"(?m)(?=^diff --git )", patch)[1:]
    selected = set(source["patch_scope"])
    # Patch order is supplied by source_packet, independent of routes.paths order.
    triggers = defaultdict(list)
    for name, part in zip(paths, parts, strict=True):
        if name not in selected or not name.endswith((*JS, ".py", ".java", ".cs", ".kt", ".go", ".rs")):
            continue
        lines = "\n".join(s[1:] for s in part.splitlines() if s.startswith(("+", "-"))
                          and not s.startswith(("+++ ", "--- ")))
        if not lines.strip():
            continue
        if ERROR.search(lines):
            triggers["silentFailure"].append(name)
        if TEST.search(name) or re.search(r"\b(?:expect|assert|test|it|describe|vi\.mock|jest\.mock)\s*[.(]", lines):
            triggers["testQuality"].append(name)
        if not TEST.search(name) and (PUBLIC.search(lines) or
                re.search(r"(^|/)(api|shared|services?|clients?|contracts?)([./]|$)", name, re.I)):
            triggers["impact"].append(name)
    result = {key: dict(paths=names, prompt=PROMPTS[key]) for key, names in triggers.items()}
    if "impact" in result:
        roots = set(triggers["impact"])
        evidence = dict(source["evidence"])
        if store:
            for file in source["files"]:
                if file["path"].endswith(JS):
                    for item in (file["base"], file["new"]):
                        if item and item["id"] not in evidence:
                            evidence[item["id"]] = store.get(item["id"]).decode()
        result["impact"]["pinnedImports"] = {
            side: consumers(source["files"], evidence, side, roots) for side in ("base", "new")
        }
    return result
