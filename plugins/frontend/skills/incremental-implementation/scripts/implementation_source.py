"""Approved source projects use a projection of committed UTF-8 files, never the user's checkout."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid

from implementation_workers import require, Repair
from implementation_preferences import allowed_roles
from implementation_git import git
import implementation_git as lab
import implementation_tdd as tdd
import implementation_strategy as strategy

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
        allowed_roles(policy)
        self.container = None
        self.images = set()
        self.cases, self.coverage = tdd.configure(self)
        self.probes = strategy.configure(self)
        self.locks = {}
        self.case_by_check = {c["check"]: key for key, c in self.cases.items()}
        for task in plan["tasks"]:
            self.validate_rules(task["checks"], set(task["writes"]), set(task["reads"] + task["writes"]))
        self.validate_rules(plan["finalChecks"], self.writes, self.names)
        self.strategies = strategy.strategies(self)

    def validate_rules(self, checks, writes, available):
        covered = set()
        for key in checks:
            rule = self.rules.get(key)
            require(isinstance(rule, dict), "missing check runner " + key)
            if key in self.probes:
                self.image_preflight(rule)
                covered.update([rule["entry"]] if rule["kind"] == "property" else rule["files"])
                continue
            if rule.get("kind") == "tdd":
                self.image_preflight(rule)
                covered.update([rule["test"], *rule["production"]])
                continue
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
        require(writes <= covered, "every write needs syntax, package or scoped probe coverage at task and final stages")

    def package_preflight(self, rule):
        require("package.json" in self.seed_files, "include committed package.json in reads")
        manifest = json.loads(self.seed_files["package.json"])
        require(isinstance(manifest, dict) and isinstance(manifest.get("scripts"), dict)
                and isinstance(rule.get("script"), str) and re.fullmatch(r"[\w:.-]+", rule["script"])
                and not rule["script"].startswith("-") and rule["script"] in manifest["scripts"],
                "unknown package script")
        self.manager = conventions(self.seed_files, manifest)["packageManager"]
        require(self.manager in ("npm", "pnpm", "yarn", "bun"), "missing or conflicting package manager")
        self.image_preflight(rule)

    def image_preflight(self, rule):
        image = rule.get("image")
        require(isinstance(image, str) and re.fullmatch(r"[a-z0-9][a-z0-9./_-]*@sha256:[0-9a-f]{64}", image),
                "checks need a pinned local Docker image")
        if image in self.images:
            return
        require(shutil.which("docker"), "container checks require local Docker")
        self.container = [shutil.which("docker"), "--host",
                          "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"]
        require(subprocess.run([*self.container, "image", "inspect", image], capture_output=True,
                               timeout=15).returncode == 0, "pinned Docker image unavailable locally")
        self.images.add(image)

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

    def production(self, key):
        return self.rules[self.cases[key]["check"]]["production"]

    def restore_red(self, root, key, record):
        case = self.cases[key]
        require(all(record[k] == v for k, v in case.items()), "TDD case changed")
        directory = lab.workpath(root, record["worktreeId"].removeprefix("t-"))
        tdd.verify_lock(directory, case, record, read)
        restored = {k: record[k] for k in ("testSha256", "fixtures", "runnerSha256")}
        if key in self.locks:
            require(all(self.locks[key][k] == v for k, v in restored.items()), "TDD evidence diverged")
        self.locks[key] = dict(restored, text=read(directory, case["test"]))

    def ask(self, role, context, content=""):
        key = context["taskId"]
        task = self.tasks.get(key)
        if role == "implementer" and context.get("phase") == "red" and key in self.locks:
            lock = self.locks[key]
            return {self.cases[key]["test"]: lock["text"]}, json.dumps(dict(replayedTest=lock["testSha256"]))
        meta = dict(kind="source", task=task or self.plan, baseline=self.plan["baseSha"],
                    inputs=self.inputs[key] if task else self.seed_files, decisions=self.design["decisions"],
                    api=self.design.get("apiIntegrations", []), exclusions=self.design["exclusions"],
                    acceptance=[a for a in self.plan["acceptance"] if not task or
                                a["id"] in task["owns"] + task["contributesTo"]])
        if task:
            meta["strategy"] = self.strategies[key]
            for check in task["checks"]:
                if check in self.probes:
                    meta.setdefault("probeContracts", {})[check] = {
                        k: val for k, val in self.rules[check].items()
                        if k in ("entry", "transform", "inverse", "domain", "viewport", "kind")
                    }
        if key in self.cases:
            case = self.cases[key]
            phase = context.get("phase")
            meta["regression"] = dict(case, phase=phase)
            if role == "implementer":
                rule = self.rules[case["check"]]
                meta["task"] = dict(task, writes=[case["test"]] if phase == "red" else rule["production"])
                if phase == "green":
                    meta["inputs"] = {**meta["inputs"], case["test"]: self.locks[key]["text"]}
        if role == "implementer" and key in self.feedback and context.get("phase") != "red":
            meta["repair"] = self.feedback[key]
        require(len(encode([meta, content])) <= 768 * 1024, "worker context exceeds budget")
        if task:
            inputs = self.inputs[key]
            meta["patterns"] = conventions(inputs, json.loads(inputs.get("package.json", "{}")), inputs)
        else:
            meta["patterns"] = self.patterns
        return self.guarded(self.workers.ask, role, context, content, project=meta)

    def normalize(self, key, value, writes=None):
        require(isinstance(value, dict) and set(value) == set(writes or self.tasks[key]["writes"]),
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

    def package(self, directory, rule, case=None):
        # Only project files enter the container. No .git, host credentials or writable host mounts.
        with tempfile.TemporaryDirectory() as tmp:
            require("," not in tmp, "unsupported Docker mount path")
            probe = rule["kind"] in strategy.PROBES
            names = rule["files"] if probe else self.names
            if case:
                task = self.tasks[self.case_by_check[case["check"]]]
                names = set(task["reads"] + task["writes"])
            for name in names:
                if (directory / name).exists():
                    target = Path(tmp) / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(read(directory, name).encode())
            label = "implementation-" + uuid.uuid4().hex
            if probe:
                require(all((Path(tmp) / name).is_file() for name in names), "missing scoped probe input")
                shutil.copyfile(strategy.SCRIPT, Path(tmp) / ".probe.cjs")
                entry = ["node", ".probe.cjs"]
            else:
                entry = tdd.runner_args(Path(tmp), case) if case else [self.manager, "run", rule["script"]]
            cmd = [*self.container, "run", *(["-i"] if case or probe else []), "--name", label, "--rm", "--pull=never", "--network=none",
                   "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=128",
                   "--memory=1g", "--cpus=1", "--read-only", "--tmpfs=/tmp:size=256m",
                   *(["--env", "HOME=/tmp"] if probe else []),
                   "--mount", f"type=bind,src={tmp},dst=/source,readonly", "--workdir=/source",
                   "--entrypoint", entry[0], rule["image"], *entry[1:]]
            try:
                if probe:
                    result = subprocess.run(cmd, input=encode(rule), timeout=120, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL)
                    require(result.returncode == 0, "probe unavailable or execution failed: " + rule["kind"])
                    return strategy.report(rule, result.stdout)
                if case:
                    oracle = encode({k: rule[k] for k in ("expected", "counterexample")})
                    result = subprocess.run(cmd, input=oracle, timeout=120, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    require(result.returncode == 0 and result.stdout in (b"red", b"green"),
                            "TDD missing case, wrong assertion or runner failure")
                    return result.stdout.decode()
                code = subprocess.run(cmd, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
            except subprocess.TimeoutExpired:
                subprocess.run([*self.container, "rm", "-f", label], capture_output=True, timeout=15, check=True)
                raise
            require(code not in (125, 126, 127), "container launch failed")
            return code == 0

    def red(self, key, directory, files, context):
        case = self.cases[key]
        name = case["test"]
        self.normalize(key, files, [name])
        self.write(key, directory, files)
        rule = self.rules[case["check"]]
        lock = dict(testSha256=tdd.sha(files[name]), fixtures=tdd.frozen_inputs(directory, self.tasks[key], read),
                    runnerSha256=tdd.sha(tdd.REPORTER + encode(rule).decode()))
        if key in self.locks:
            require(all(self.locks[key][k] == v for k, v in lock.items()), "TDD frozen inputs changed")
        require(self.guarded(self.package, directory, rule, case) == "red", "TDD expected failure already passes")
        tdd.verify_lock(directory, case, lock, read)
        self.locks[key] = dict(lock, text=files[name])
        return dict(**case, **lock, baseSha=context["baseSha"], worktreeId=context["worktreeId"], phase="red")

    def test(self, directory, checks):
        results = []
        for key in checks:
            rule = self.rules[key]
            kind = rule["kind"]
            if key in self.probes:
                result = self.guarded(self.package, directory, rule)
                results.append(dict(id=key, exitCode=0, observation=result, **self.probes[key]))
                continue
            if kind == "tdd":
                owner = self.case_by_check[key]
                case, lock = self.cases[owner], self.locks[owner]
                tdd.verify_lock(directory, case, lock, read)
                require(lock["runnerSha256"] == tdd.sha(tdd.REPORTER + encode(rule).decode()), "TDD runner changed")
                if self.guarded(self.package, directory, rule, case) != "green":
                    raise Repair("regression still fails: " + key)
                results.append(dict(id=key, kind=kind, phase="green", case=case["case"], exitCode=0,
                                    testSha256=lock["testSha256"], runnerSha256=lock["runnerSha256"]))
                continue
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
