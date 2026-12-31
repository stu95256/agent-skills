"""Approved source projects use a projection of committed UTF-8 files, never the user's checkout."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

from implementation_workers import require, Repair, role_efforts, valid_model_id
from implementation_git import git
from implementation_paths import PLUGIN, REVIEW
import implementation_git as lab
import implementation_ledger as ledger

# Branch review is the only controller integration that needs review scripts.
sys.path.insert(0, str(REVIEW))
from review_evidence import EvidenceStore, canonical_json
from review_snapshot import capture_snapshot
from review_finalize import finalize

WRITE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".vue", ".css", ".scss", ".html"}
READ = WRITE | {".md", ".json", ".graphql", ".yaml", ".yml"}
LIMIT = 128 * 1024


def conventions(files, manifest, sources=None):
    require(isinstance(manifest, dict) and isinstance(manifest.get("scripts", {}), dict),
            "invalid package.json")
    locks = {"package-lock.json": "npm", "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn",
             "bun.lock": "bun", "bun.lockb": "bun"}
    present = sorted(set(locks).intersection(files))
    managers = {locks[name] for name in present}
    declared = str(manifest.get("packageManager", "")).split("@")[0]
    if declared:
        managers.add(declared)
    manager = next(iter(managers)) if len(managers) == 1 else None
    scripts = sorted(manifest.get("scripts", {}))
    clients = []
    for path in sorted(files):
        if Path(path).suffix.lower() not in WRITE:
            continue
        text = (sources or {}).get(path, "")
        calls = sorted(set(re.findall(r"\b(fetch|axios|useQuery|useMutation|useSWR|httpClient|apiClient|get|post|put|patch|delete)\s*(?:<[^>\n]*>)?\s*\(", text)))
        if calls or re.search(r"(^|/)(api|services?|client|queries|hooks)(/|[.])", path, re.I):
            clients.append(dict(path=path, calls=calls))
    return dict(packageManager=manager, managerConflict=len(managers) > 1,
                lockfiles=present, scripts=scripts, apiCandidates=clients[:50],
                checkCandidates=[k for k in scripts if re.match(r"^(test|lint|typecheck|type-check|build|check)(:|$)", k)])


def review_request(root, repo, initial, sha):
    lab.child(root, "review").mkdir(mode=0o700, exist_ok=True)
    store = EvidenceStore(repo, root / "review")
    snapshot = capture_snapshot(store, "branch", sha, initial)
    return dict(repo=str(repo), store=str(store.root), source=sha, target=initial,
                snapshot=store.publish(canonical_json(snapshot)), snapshotId=snapshot["snapshot_id"])


def accept(root, plan):
    path, repo, settings = lab.identify(root)
    with ledger.controller(path), ledger.connect(path, True, tag=lab.TAG) as db:
        result = lab.status(root)
        require(settings.get("worker") == "source" and result["status"] == "completed",
                "completed source run required")
        request = result["branchReview"]
        require(request and plan.get("snapshot") == request["snapshot"], "different review snapshot")
        store = EvidenceStore(repo, lab.child(root, "review"))
        manifest = finalize(store, plan)
        sha = result["integrationHead"]
        require(manifest["valid"] and manifest["mode"] == "branch" and manifest["verdict"] == "Approve"
                and manifest["snapshot_id"] == request["snapshotId"]
                and manifest["profile"] == "deep" and not manifest["confirmed_findings"]
                and manifest["git_identities"] == dict(source_sha=sha, target_sha=settings["initial"],
                                                       merge_base_sha=settings["initial"]),
                "need complete Deep Branch Review approval for this integration")
        receipt = dict(sha=sha, patchSha256=result["patchSha256"], manifest=store.publish(canonical_json(manifest)))
        require(lab.status(root)["patchSha256"] == receipt["patchSha256"], "patch changed during review")
        db.execute("INSERT INTO events(task,attempt,state,detail,at) VALUES('final',1,'branch_approved',?,strftime('%s','now'))",
                   (json.dumps(receipt),))
        return dict(status="approved", patch=result["patch"], **receipt)


def branch_review(root, policy, command, timeout, *, scheduling=None):
    import review_packets as packets
    from review_dispatch import run_stage
    path, repo, settings = lab.identify(root)
    require(settings.get("worker") == "source" and settings["policyHash"] == hashlib.sha256(encode(policy)).hexdigest(),
            "review policy mismatch")
    scopes = policy.get("branchScopes")
    require(isinstance(scopes, list) and scopes and all(isinstance(s, dict) and
            set(s) <= {"skill", "paths", "context"} and isinstance(s.get("skill"), str)
            and isinstance(s.get("paths"), list) for s in scopes), "authorize branchScopes in policy")
    models = policy["models"]
    efforts = role_efforts(policy.get("efforts", {}))
    plugin = PLUGIN
    with ledger.controller(path):
        state = lab.status(root)
        require(state.get("deliveryStatus") == "awaiting_branch_review" and state.get("branchReview"),
                "no pending branch review")
        store = EvidenceStore(repo, lab.child(root, "review"))
        routes = dict(profile="deep", scopes=scopes, models=dict(primary=models["reviewer"],
                                                                 validator=models["verifier"]),
                      efforts=dict(primary=efforts["reviewer"], validator=efforts["verifier"]))
        draft, primary = packets.build_plan(store, plugin, state["branchReview"]["snapshot"], routes)

        def dispatch(stage):
            outcome = run_stage(plugin, Path(stage["path"]), command=command, timeout=timeout,
                                max_retries=0, **(scheduling or {}))
            packets.collect(store, draft, outcome["manifest"])

        dispatch(primary)
        validation = packets.validation_plan(store, plugin, draft)
        require(validation["mechanically_complete"] and validation["stage"], "incomplete branch coverage")
        dispatch(validation["stage"])
        result = packets.finish(store, draft)
        result["reviewPlan"] = packets.freeze(store, draft)
    if result["verdict"] != "Approve":
        return dict(status="blocked", **result)
    return dict(result, **accept(root, draft))


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()


def read(directory, name):
    path = directory / name
    require(path.resolve() == path and path.is_file() and path.stat().st_size <= LIMIT, "invalid source " + name)
    return path.read_bytes().decode()


def node(args, data):
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "LANG") if k in os.environ}
    return subprocess.run([shutil.which("node"), *args], input=data, env=env,
                          cwd=tempfile.gettempdir(), capture_output=True, timeout=15)


class Source:
    mode = "source"

    def __init__(self, repo, plan, digest, report, design, policy, repairs):
        self.repo, self.plan, self.digest, self.report = repo, plan, digest, report
        self.tasks = {t["id"]: t for t in plan["tasks"]}
        self.feedback, self.inputs = {}, {}
        self.design, self.policy, self.repairs = design, policy, repairs
        self.policy_hash = hashlib.sha256(encode(policy)).hexdigest()
        require(policy.get("approval") == "isolated-source" and policy.get("planReviewed") is True,
                "independent review and isolated-source approval required")
        require(type(policy.get("maxRepairs")) is int and repairs <= policy["maxRepairs"], "repair limit exceeded")
        self.writes = {p for t in plan["tasks"] for p in t["writes"]}
        require(self.writes == set(plan["scope"]), "source scope must equal planned writes")
        self.names = self.writes.union(*(t["reads"] for t in plan["tasks"]))
        allowed = policy.get("reads")
        require(isinstance(allowed, list) and all(isinstance(s, str) for s in allowed)
                and self.names <= set(allowed), "explicit read authorization required for all files")
        require(len(self.names) <= 100 and "final" not in self.tasks, "source limits or reserved task ID")
        self.seed_files = {}
        base = plan["baseSha"]
        entries = git(repo, "ls-tree", "-r", "-z", base, "--", *sorted(self.names))
        tree = {}
        for row in entries.strip("\0").split("\0"):
            if row:
                meta, name = row.split("\t", 1)
                tree[name] = meta.split()
        for name in self.names:
            path = Path(name)
            require(path.suffix.lower() in (WRITE if name in self.writes else READ)
                    and not any(s.startswith(".") or s.lower() == "node_modules" for s in path.parts)
                    and not re.search(r"(?i)(^|[/._-])(secrets?|tokens?|credentials?|private)([/._-]|$)", name),
                    "unsupported source path " + name)
            if name not in tree:
                require(name in self.writes, "missing source file")
                continue
            mode, kind, oid = tree[name]
            require(mode == "100644" and kind == "blob", "source requires regular non-executable files")
            require(int(git(repo, "cat-file", "-s", oid)) <= LIMIT, "source file too large")
            text = git(repo, "cat-file", "blob", oid, raw=True).decode()
            require("\0" not in text, "binary source")
            self.seed_files[name] = text
        require(len(encode(self.seed_files)) + len(encode(plan)) + len(encode(design)) <= 384 * 1024,
                "source context too large, split the plan")
        self.rules = policy.get("runners")
        manifest = json.loads(self.seed_files.get("package.json", "{}"))
        self.patterns = conventions(self.seed_files, manifest, self.seed_files)
        require(isinstance(self.rules, dict), "missing check runners")
        models = policy.get("models")
        require(isinstance(models, dict) and set(models) == {"implementer", "verifier", "reviewer"}
                and all(isinstance(m, str) and valid_model_id(m)
                        for m in models.values()), "explicit BYOK provider/id role models required")
        role_efforts(policy.get("efforts", {}))
        self.container = None
        for task in plan["tasks"]:
            self.validate_rules(task["checks"], set(task["writes"]), set(task["reads"] + task["writes"]))
        self.validate_rules(plan["finalChecks"], self.writes, self.names)

    def validate_rules(self, checks, writes, available):
        covered = set()
        for key in checks:
            rule = self.rules.get(key)
            require(isinstance(rule, dict), "missing check runner " + key)
            if rule.get("kind") == "package":
                self.package_preflight(rule)
                covered.update(writes)
                continue
            path = rule.get("path")
            require(isinstance(path, str) and path in available, "check outside declared files " + key)
            if rule.get("kind") == "syntax":
                require(path.endswith((".js", ".mjs", ".ts")) and shutil.which("node"), "unsupported syntax check")
                if path.endswith(".ts"):
                    require(node(["-e", "process.exit(typeof require('node:module').stripTypeScriptTypes==='function'?0:1)"],
                                 b"").returncode == 0, "TS syntax needs Node.js with stripTypeScriptTypes")
                covered.add(path)
            else:
                require(rule.get("kind") == "contains" and isinstance(rule.get("text"), str)
                        and rule["text"].strip(), "unsupported check " + key)
        require(writes <= covered, "every write needs syntax or package coverage at task and final stages")

    def package_preflight(self, rule):
        image = rule.get("image")
        require(isinstance(image, str) and re.fullmatch(r"[a-z0-9][a-z0-9./_-]*@sha256:[0-9a-f]{64}", image),
                "package checks need a pinned local Docker image")
        require("package.json" in self.seed_files, "include committed package.json in reads")
        manifest = json.loads(self.seed_files["package.json"])
        require(isinstance(manifest, dict) and isinstance(manifest.get("scripts"), dict)
                and isinstance(rule.get("script"), str) and re.fullmatch(r"[\w:.-]+", rule["script"])
                and not rule["script"].startswith("-") and rule["script"] in manifest["scripts"],
                "unknown package script")
        self.manager = conventions(self.seed_files, manifest)["packageManager"]
        require(self.manager in ("npm", "pnpm", "yarn", "bun"), "missing or conflicting package manager")
        require(shutil.which("docker"), "package checks require local Docker")
        self.container = [shutil.which("docker"), "--host",
                          "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"]
        require(subprocess.run([*self.container, "image", "inspect", image], capture_output=True,
                               timeout=15).returncode == 0, "pinned Docker image unavailable locally")

    def authorize(self, models):
        require(self.policy.get("models") == models, "role models differ from authorized IDs")

    def seed(self, repo):
        for name, text in self.seed_files.items():
            path = repo / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(text.encode())

    def bind(self, root, base, slots):
        self.root = root
        return self.digest, self.report

    def check_resume(self, root, settings):
        self.root = root
        require(settings["policyHash"] == self.policy_hash and settings["sourceBase"] == self.plan["baseSha"]
                and settings["repairs"] == self.repairs, "source authorization changed")
        require(not any(root.glob("active-*")), "unconfirmed worker or container termination, quarantine run")
        require(git(root / "repo", "remote") == "", "unexpected remote")
        for path, content in self.seed_files.items():
            require(git(root / "repo", "show", settings["initial"] + ":" + path, raw=True) == content.encode(),
                    "source projection changed")

    def guarded(self, func, *args, **kwargs):
        marker = self.root / ("active-" + uuid.uuid4().hex)
        marker.touch(exist_ok=False)
        try:
            result = func(*args, **kwargs)
        except ValueError:
            marker.unlink()
            raise
        marker.unlink()
        return result

    def prepare(self, key, directory):
        task = self.tasks[key]
        self.inputs[key] = {p: read(directory, p) for p in set(task["reads"] + task["writes"])
                            if p in task["reads"] or (directory / p).exists()}

    def ask(self, role, context, content=""):
        key = context["taskId"]
        task = self.tasks.get(key)
        meta = dict(kind="source", task=task or self.plan, baseline=self.plan["baseSha"],
                    inputs=self.inputs[key] if task else self.seed_files, decisions=self.design["decisions"],
                    api=self.design.get("apiIntegrations", []), exclusions=self.design["exclusions"],
                    acceptance=[a for a in self.plan["acceptance"] if not task or
                                a["id"] in task["owns"] + task["contributesTo"]])
        if role == "implementer" and key in self.feedback:
            meta["repair"] = self.feedback[key]
        require(len(encode([meta, content])) <= 768 * 1024, "worker context exceeds budget")
        if task:
            inputs = self.inputs[key]
            meta["patterns"] = conventions(inputs, json.loads(inputs.get("package.json", "{}")), inputs)
        else:
            meta["patterns"] = self.patterns
        return self.guarded(self.workers.ask, role, context, content, project=meta)

    def normalize(self, key, value):
        require(isinstance(value, dict) and set(value) == set(self.tasks[key]["writes"]),
                "worker write scope mismatch")
        for path, text in value.items():
            require(isinstance(text, str) and text.strip() and "\0" not in text
                    and len(text.encode()) <= LIMIT, "invalid file content")
            if self.inputs[key].get(path) == text:
                raise Repair("unchanged file " + path)
        return value

    def write(self, key, directory, files):
        for name, text in files.items():
            path = directory / name
            require(path.resolve() == path and not path.is_symlink(), "linked write")
            path.parent.mkdir(parents=True, exist_ok=True)
            if name in self.inputs[key]:
                require(read(directory, name) == self.inputs[key][name], "stale source")
                path.unlink()
            with path.open("xb") as stream:
                stream.write(text.encode())

    def package(self, directory, rule):
        # Only project files enter the container. No .git, host credentials or writable host mounts.
        with tempfile.TemporaryDirectory() as tmp:
            require("," not in tmp, "unsupported Docker mount path")
            for name in self.names:
                if (directory / name).exists():
                    target = Path(tmp) / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(read(directory, name).encode())
            label = "implementation-" + uuid.uuid4().hex
            cmd = [*self.container, "run", "--name", label, "--rm", "--pull=never", "--network=none",
                   "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=128",
                   "--memory=1g", "--cpus=1", "--read-only", "--tmpfs=/tmp:size=256m",
                   "--mount", f"type=bind,src={tmp},dst=/source,readonly", "--workdir=/source",
                   "--entrypoint", self.manager, rule["image"], "run", rule["script"]]
            try:
                code = subprocess.run(cmd, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
            except subprocess.TimeoutExpired:
                subprocess.run([*self.container, "rm", "-f", label], capture_output=True, timeout=15, check=True)
                raise
            require(code not in (125, 126, 127), "container launch failed")
            return code == 0

    def test(self, directory, checks):
        results = []
        for key in checks:
            rule = self.rules[key]
            kind = rule["kind"]
            if kind == "package":
                passed = self.guarded(self.package, directory, rule)
            else:
                text = read(directory, rule["path"])
                if kind == "contains":
                    passed = rule["text"] in text
                else:
                    data = text.encode()
                    if rule["path"].endswith(".ts"):
                        strip = node(["-e", "process.stdout.write(require('node:module').stripTypeScriptTypes("
                                      "require('node:fs').readFileSync(0,'utf8')))"], data)
                        if strip.returncode:
                            raise Repair("TS parsing failed " + key)
                        data = strip.stdout
                    passed = node(["--input-type=module", "--check"], data).returncode == 0
            if not passed:
                raise Repair(f"{kind} check failed: {key}")
            results.append(dict(id=key, kind=kind, exitCode=0))
        return results

    def final(self, directory, sha):
        files = {p: read(directory, p) for p in self.writes}
        _, proof = self.ask("reviewer", dict(taskId="final", planHash=self.digest, taskHead=sha), files)
        return proof

    def export(self, root, repo, initial, sha):
        require(git(self.repo, "rev-parse", "HEAD") == self.plan["baseSha"], "source HEAD moved")
        changed = git(repo, "diff", "--name-only", "-z", "--no-renames", initial, sha)
        require(set(changed.strip("\0").split("\0")) == self.writes, "final scope mismatch")
        patch = git(repo, "diff", "--binary", "--no-renames", initial, sha, raw=True)
        pending = root / "pending.patch"
        for existing in (pending, root / "changes.patch"):
            if existing.exists() or existing.is_symlink():
                require(lab.child(root, existing.name).read_bytes() == patch, "unexpected patch during recovery")
                git(repo, "apply", "--check", "--cached", str(existing))
                if existing == pending:
                    require(not (root / "changes.patch").exists(), "duplicate patch")
                    pending.rename(root / "changes.patch")
                return hashlib.sha256(patch).hexdigest()
        with pending.open("xb") as f:
            f.write(patch)
        git(repo, "apply", "--check", "--cached", str(pending))
        pending.rename(root / "changes.patch")
        return hashlib.sha256(patch).hexdigest()
