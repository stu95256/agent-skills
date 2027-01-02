"""Bounded read-only MCP service over one verified review snapshot."""
from pathlib import Path
import re
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from review_context import estimate
from review_evidence import EvidenceError, EvidenceStore, canonical_json, git_environment, git_prefix
from review_packages import package_bytes
from review_preflight import load_object
from review_snapshot import JS_LOCKFILES, verify_snapshot


def tool(name, description, required, optional=()):
    fields = {"side": {"type": "string", "enum": ["base", "new"]}}
    for key in (*required, *optional):
        fields[key] = {"type": "integer" if key in ("start", "end", "offset") else "string"}
    return dict(name=name, description=description, inputSchema=dict(
        type="object", properties=fields, required=["side", *required], additionalProperties=False))


TOOLS = {t["name"]: t for t in (
    tool("list", "List eligible pinned paths. Optional repo-relative prefix and zero-based offset.", (), ("prefix", "offset")),
    tool("search", "Literal case-sensitive text search. Returns matching paths and line numbers. Continue at next offset.",
         ("query",), ("prefix", "offset")),
    tool("read", "Read pinned UTF-8 source. Inclusive 1-based lines, end clipped to EOF.", ("path", "start", "end")),
    tool("package", "Direct npm dependency version. path is the owning package.json.", ("path", "name")),
)}
BLOCKED = set(JS_LOCKFILES) | {".git", "node_modules", ".npmrc", ".yarnrc", ".yarnrc.yml",
                               ".netrc", ".ssh", ".aws", ".git-credentials", ".pypirc", ".gnupg"}


def eligible(path, entry):
    parts = path.lower().split("/")
    return (entry["mode"] in ("100644", "100755") and "\\" not in path
            and not any(p in BLOCKED or p.startswith(".env") or p in ("", ".", "..") for p in parts)
            and not re.search(r"(?i)(?:^|/)(?:id_rsa|id_ed25519|credentials|secrets?)(?:\.|$)|\.(pem|key|pfx|p12)$", path))


def blobs(repo, ids):
    # Only exact object IDs from verified tree entries. Never use revision:path or a checkout.
    if not ids:
        return
    if any(not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", oid) for oid in ids):
        raise EvidenceError("invalid frozen object ID")
    cmd = git_prefix(repo) + ["cat-file"]
    env = git_environment()
    # Check sizes first so searching past a large asset never decompresses its contents.
    sizes = subprocess.run(cmd + ["--batch-check"], input="".join(oid + "\n" for oid in ids).encode(),
                           capture_output=True, env=env, check=False)
    headers = sizes.stdout.splitlines()
    if sizes.returncode or len(headers) != len(ids):
        raise EvidenceError("cannot inspect frozen blobs")
    with subprocess.Popen(cmd + ["--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=env) as proc:
        try:
            for oid, line in zip(ids, headers):
                header = line.split()
                if len(header) != 3 or header[:2] != [oid.encode(), b"blob"]:
                    raise EvidenceError("missing pinned source")
                size = int(header[2])
                if size > 2_000_000:
                    yield None
                    continue
                proc.stdin.write((oid + "\n").encode())
                proc.stdin.flush()
                if proc.stdout.readline().split() != header:
                    raise EvidenceError("Git blob header mismatch")
                data = proc.stdout.read(size)
                if len(data) != size or proc.stdout.read(1) != b"\n":
                    raise EvidenceError("short Git blob")
                try:
                    yield None if b"\0" in data else data.decode("utf8")
                except UnicodeError:
                    yield None
        finally:
            proc.kill()


class Explorer:
    def __init__(self, store, snapshot):
        self.store, self.snapshot = store, snapshot
        self.packages, self.cache = {}, {}

    def execute(self, name, args):
        if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
            raise EvidenceError("unknown tool")
        schema = TOOLS[name]["inputSchema"]
        if not (set(schema["required"]) <= args.keys() <= schema["properties"].keys()):
            raise EvidenceError("wrong arguments")
        for key, value in args.items():
            if schema["properties"][key]["type"] == "integer":
                if type(value) is not int or value < 0:
                    raise EvidenceError("invalid integer")
            elif not isinstance(value, str) or len(value) > 512:
                raise EvidenceError("invalid string")
        side = args["side"]
        if side not in ("base", "new"):
            raise EvidenceError("invalid side")
        tree = self.snapshot[side + "_entries"]
        path = args.get("path")
        if path is not None and (path not in tree or not eligible(path, tree[path])):
            raise EvidenceError("path unavailable")
        if name == "package":
            return load_object(package_bytes(self.store, self.snapshot, args, self.packages).decode())
        if name == "read":
            start, end = args["start"], args["end"]
            if not 1 <= start <= end < start + 300:
                raise EvidenceError("invalid range")
            oid = tree[path]["blob"]
            text, = blobs(self.store.repo, [oid])
            if text is None:
                raise EvidenceError("unsupported file")
            lines = text.split("\n")
            if start > len(lines):
                raise EvidenceError("range past EOF")
            return dict(blob=oid, end=min(end, len(lines)), lines=len(lines), text="\n".join(lines[start-1:end]))
        prefix, offset = args.get("prefix", ""), args.get("offset", 0)
        paths = sorted(p for p in tree if p.startswith(prefix) and eligible(p, tree[p]))
        if name == "list":
            return dict(paths=paths[offset:offset+60], next=offset+60 if len(paths) > offset+60 else None)
        query = args["query"]
        if not query or "\n" in query:
            raise EvidenceError("expected literal on one line")
        page = paths[offset:offset+2000]
        matches, skipped = [], 0
        for path, text in zip(page, blobs(self.store.repo, [tree[p]["blob"] for p in page])):
            offset += 1
            if text is None:
                skipped += 1
            elif query in text:
                hits, total = [], 0
                for number, line in enumerate(text.split("\n"), 1):
                    if query in line:
                        total += 1
                        if len(hits) < 12:
                            hits.append(number)
                matches.append(dict(path=path, lines=hits, total=total))
                if len(matches) == 24:
                    break
        return dict(matches=matches, skipped=skipped, next=offset if offset < len(paths) else None)

    def evidence(self, name, args):
        key = canonical_json([name, args])
        if key not in self.cache:
            result = self.execute(name, args)
            raw = canonical_json(dict(kind="snapshot-access-v1", snapshot_id=self.snapshot["snapshot_id"],
                                      tool=name, arguments=args, result=result))
            if len(raw) > 15000:
                raise EvidenceError("result too large")
            self.cache[key] = raw
        return self.cache[key]


class Session:
    def __init__(self, explorer, budget):
        self.explorer = explorer
        self.remaining = budget["tokens"]
        self.calls = dict(search=budget["searches"], read=budget["reads"])

    def call(self, name, args):
        group = {"list": "search", "package": "read"}.get(name, name)
        if self.calls.get(group, 0) <= 0:
            raise EvidenceError("call limit reached")
        self.calls[group] -= 1
        raw = self.explorer.evidence(name, args)
        cost = estimate(raw) + 100
        if cost > self.remaining:
            raise EvidenceError("narrow the query or range to fit the remaining budget")
        self.remaining -= cost
        return raw


def verify_discoveries(store, snapshot, dispatched, evidence):
    """Rebuild the ledger from frozen CLI events and replay queries against the verified tree."""
    explorer = Explorer(store, snapshot)
    discoveries = {}
    verified = set()
    for seat, row in dispatched.items():
        for attempt in row["attempts"]:
            if not attempt.get("snapshotBudget"):
                if attempt.get("snapshotCalls"):
                    raise EvidenceError("unauthorized discovery")
                continue
            if row["job"]["resultKind"] != "primary":
                raise EvidenceError("only primary reviewers can explore")
            if "snapshotCalls" not in attempt and attempt["status"] != "returned":
                continue
            import review_copilot  # Locate the trusted shared runtime for standalone finalization.
            from copilot.usage import _events, snapshot_calls
            live = snapshot_calls(_events(store.verify_descriptor(attempt["stdout"])))
            saved = snapshot_calls(_events(store.verify_descriptor(attempt["sessionEvents"]))) if "sessionEvents" in attempt else []
            if (live or saved) != attempt.get("snapshotCalls") or (live and saved and live != saved):
                raise EvidenceError("snapshot ledger differs from CLI history")
            session = Session(explorer, attempt["snapshotBudget"])
            ids = set()
            for call in live or saved:
                key = call.get("evidence_id")
                if not key:
                    continue
                raw = session.call(call["tool"], call["arguments"])
                if key not in evidence or store.get(key) != raw:
                    raise EvidenceError("discovered evidence differs from pinned source")
                ids.add(key)
                verified.add(key)
            if attempt is row["attempt"] and ids:
                discoveries[seat] = sorted(ids)
    return discoveries, verified


def server_factory(store, snapshot, budget):
    def configure(root):
        config = root / "snapshot.json"
        config.write_bytes(canonical_json(dict(repo=str(store.repo), store=str(store.root),
                                               snapshot=snapshot, budget=budget)))
        return dict(type="local", command=sys.executable, args=["-I", str(Path(__file__).resolve()), str(config)],
                    tools=list(TOOLS))
    return configure


def serve(config):
    store = EvidenceStore(Path(config["repo"]), Path(config["store"]))
    snapshot = verify_snapshot(store, config["snapshot"])
    session = Session(Explorer(store, snapshot), config["budget"])
    for line in sys.stdin.buffer:
        request = load_object(line.decode())
        if "id" not in request:
            continue
        response = dict(jsonrpc="2.0", id=request["id"])
        method, params = request["method"], request.get("params", {})
        if method == "initialize":
            response["result"] = dict(protocolVersion=params["protocolVersion"], capabilities={"tools": {}},
                                      serverInfo=dict(name="snapshot", version="1.0.0"))
        elif method == "tools/list":
            response["result"] = dict(tools=list(TOOLS.values()))
        elif method == "ping":
            response["result"] = {}
        elif method == "tools/call":
            try:
                raw = session.call(params["name"], params.get("arguments", {}))
                ref = store.publish(raw)
                body = dict(evidence_id=ref["id"], evidence=load_object(raw.decode()), remaining=session.remaining)
            except (ValueError, KeyError, OSError, TypeError, OverflowError):
                body = dict(error="Unavailable or over budget. Check arguments, narrow the range or report a gap.",
                            remaining=session.remaining)
            response["result"] = dict(content=[dict(type="text", text=canonical_json(body).decode().strip())])
        else:
            response["error"] = dict(code=-32601, message="unsupported method")
        sys.stdout.buffer.write(canonical_json(response))
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    serve(load_object(Path(sys.argv[1]).read_text(encoding="utf8")))

