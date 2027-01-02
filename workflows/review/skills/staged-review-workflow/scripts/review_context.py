"""Budget and select immutable evidence for one review assignment."""
import ast
import re

from review_evidence import EvidenceError, canonical_json
from review_preflight import load_object
from review_snapshot import view


def estimate(data):
    # Provider-independent approximation. Charge non-ASCII bytes more.
    ascii_bytes = len(data.decode("utf8").encode("ascii", "ignore"))
    return (ascii_bytes + 2) // 3 + len(data) - ascii_bytes


def budget(limits, cap=None):
    if cap is not None and (type(cap) is not int or cap <= 0):
        raise EvidenceError("worker_budget must be a positive token count")
    prompt = limits.get("max_prompt_tokens")
    window = limits.get("max_context_window_tokens")
    if prompt:
        return min(cap or prompt, min(prompt, window or prompt) * 70 // 100)
    if window:
        return min(cap or window, window * 60 // 100)
    return cap or 32000


def sections(store, snapshot):
    raw = store.get(snapshot["patch"]["id"])
    parts = re.split(rb"(?m)(?=^diff --git )", raw)
    if parts[0] or len(parts) != len(snapshot["files"]) + 1:
        raise EvidenceError("cannot map complete patch sections to frozen paths")
    return {file["path"]: re.split(rb"(?m)(?=^@@ -)", part)
            for file, part in zip(snapshot["files"], parts[1:])}


def scoped_patch(parts, paths, cells):
    selected = set(paths)
    ranges = {}
    for cell in cells:
        if "hunks" in cell:
            start, end = cell["hunks"]
            if not 1 <= start < end <= len(parts[cell["path"]]):
                raise EvidenceError("invalid hunk range")
            ranges.setdefault(cell["path"], set()).update(range(start, end))
    # Claims can combine a full-file assignment and a narrower specialist cell.
    for cell in cells:
        if "hunks" not in cell:
            ranges.pop(cell["path"], None)
    return b"".join(chunk for path, chunks in parts.items() if path in selected
                    for i, chunk in enumerate(chunks)
                    if not i or path not in ranges or i in ranges[path])


def verify_ranges(parts, cells):
    groups = {}
    for cell in cells:
        groups.setdefault((cell["skill_used"], cell["path"]), []).append(cell)
    for (_, path), group in groups.items():
        if not any("hunks" in c for c in group):
            continue
        cursor = 1
        for start, end in sorted(c.get("hunks", [0, 0]) for c in group):
            if type(start) is not int or type(end) is not int or start != cursor or end <= start:
                raise EvidenceError("overlapping or missing patch hunks")
            cursor = end
        if cursor != len(parts[path]):
            raise EvidenceError("incomplete patch hunk coverage")


def excerpt_bytes(store, file, side, start, end, lines=None):
    if side not in ("base", "new") or not file.get(side) or "content" not in file[side]:
        raise EvidenceError("excerpt needs an available frozen side")
    origin = file[side]["content"]["id"]
    if lines is None:
        lines = store.get(origin).split(b"\n")
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
        raise EvidenceError("invalid frozen excerpt range")
    header = dict(kind="review-excerpt-v1", path=file["path"], side=side, origin=origin, start=start, end=end)
    return canonical_json(header) + b"\n".join(lines[start-1:end])


def verify_excerpts(store, snapshot, requests):
    """Reconstruct labeled excerpts from the pinned file instead of trusting a claimed origin."""
    if not requests:
        return
    paths = [request["path"] for request in requests.values()]
    files = {f["path"]: f for f in view(store, snapshot, paths)["files"]}
    for key, request in requests.items():
        expected = excerpt_bytes(store, files[request["path"]], request["side"], request["start"], request["end"])
        if expected != store.get(key):
            raise EvidenceError("excerpt differs from pinned file or range")


def windows(raw, lines, path, hunks):
    definitions = []
    if path.endswith(".py") and len(raw) <= 2_000_000:
        try:
            tree = ast.parse(raw.decode())
            definitions = [(node.lineno, node.end_lineno) for node in ast.walk(tree)
                           if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        except (SyntaxError, ValueError, RecursionError):
            pass
    ranges = []
    for hunk in hunks:
        match = re.match(rb"@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", hunk)
        if not match:
            raise EvidenceError("cannot identify new-side hunk lines")
        a = max(1, int(match[1]))
        b = min(len(lines), a + max(1, int(match[2] or 1)) - 1)
        start, end = max(1, a - 16), min(len(lines), b + 16)
        for left, right in definitions:
            if left <= a + 3 and right >= b - 3 and right - left <= 160:
                start, end = min(start, left), max(end, right)
        if not definitions:
            for i in range(a - 1, max(-1, a - 81), -1):
                if re.match(rb"\s*(?:export |public |private |static |async )*(?:function|class|def|func|fn|const)\s", lines[i]):
                    start = min(start, i + 1)
                    break
        if ranges and start <= ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], max(end, ranges[-1][1]))
        else:
            ranges.append((start, end))
    return ranges


def select(store, files, paths, parts, span, requests, compact, context):
    """Keep explicitly requested context. Optional changed-file text can fall back to diff."""
    selected = {}
    required = set()
    by_changed_path = {path: set() for path in paths}
    for file in files:
        path = file["path"]
        if path in context:
            for side in ("base", "new"):
                if file.get(side) and "content" in file[side]:
                    ref = file[side]["content"]
                    selected[ref["id"]] = ref
                    required.add(ref["id"])
        elif path in paths and not compact and file["base"] and file["new"] and len(parts[path]) > 1:
            ref = file["new"].get("content")
            if not ref:
                raise EvidenceError("submodule requires explicit review")
            raw = store.get(ref["id"])
            if len(raw) <= 4096 and not span:
                selected[ref["id"]] = ref
                by_changed_path[path].add(ref["id"])
            else:
                hunks = parts[path][slice(*(span or [1, None]))]
                lines = raw.split(b"\n")
                for start, end in windows(raw, lines, path, hunks):
                    ref = store.publish(excerpt_bytes(store, file, "new", start, end, lines))
                    selected[ref["id"]] = ref
                    by_changed_path[path].add(ref["id"])
    by_path = {f["path"]: f for f in files}
    for request in requests:
        ref = store.publish(excerpt_bytes(store, by_path[request["path"]], request["side"],
                                          request["start"], request["end"]))
        selected[ref["id"]] = ref
        required.add(ref["id"])
    return selected, required, by_changed_path


def verify_packet(store, snapshot, parts, assigned, job):
    data = store.get("sha256:" + job["promptSha256"])
    packet = load_object(data.decode().strip().split("\n")[-1])
    patch = snapshot["patch"]["id"]
    paths = [c["path"] for c in assigned]
    expected = scoped_patch(parts, paths, assigned)
    if (packet.get("cells") != assigned or packet.get("patch_id") != patch
            or packet.get("patch_scope") != sorted(paths)
            or packet["evidence"].get(patch, "").encode() != expected):
        raise EvidenceError("packet does not contain the assigned frozen hunks")
    for key in {key for c in assigned for key in c["evidence_ids"]} - {patch}:
        if key not in packet["evidence"] or packet["evidence"][key].encode() != store.get(key):
            raise EvidenceError("packet evidence differs from frozen source")
