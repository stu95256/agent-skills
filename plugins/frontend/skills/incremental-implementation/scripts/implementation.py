# /// script
# requires-python = ">=3.10"
# dependencies = ["jsonschema==4.26.0"]
# ///
"""V2 planning, simulations and isolated source implementation."""
import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from graphlib import TopologicalSorter
from itertools import combinations
from pathlib import Path, PureWindowsPath

from jsonschema import Draft202012Validator
import implementation_ledger as ledger
import implementation_git as lab

from implementation_paths import DESIGN, RUNTIME, SPEC

sys.path.insert(0, str(RUNTIME))
from copilot import settings as dispatch_settings
from copilot.diagnostics import event, logged


def require(value, reason):
    if not value:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def load(path):
    with path.open("rb") as stream:
        raw = stream.read(4_194_305)
    require(len(raw) <= 4_194_304, "input exceeds 4 MiB")
    data = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf8")
    require(isinstance(data, dict), "expected a JSON object")
    return data, hashlib.sha256(raw).hexdigest()


def validate_schema(data, path, kind=None):
    schema, _ = load(path)
    if kind:
        schema = {"$defs": schema["$defs"], "$ref": "#/$defs/" + kind}
    error = next(Draft202012Validator(schema).iter_errors(data), None)
    if error:
        raise ValueError(f"{path.name} {error.json_path}: {error.validator} failed")


def git(repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1")
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=env,
                          timeout=20, encoding="utf8", errors="strict")
    require(proc.returncode == 0, f"Git {args[0]} failed")
    return proc.stdout.rstrip("\n")


def head(repo):
    root = Path(git(repo, "rev-parse", "--show-toplevel"))
    require(root.samefile(repo), "--repo must be the working tree root")
    return git(repo, "rev-parse", "--verify", "HEAD^{commit}")


def doctor(repo):
    cli = shutil.which("copilot")
    shim = cli and "copilot-shim" in cli.lower()
    from implementation_source import conventions
    base = head(repo)
    files = git(repo, "ls-tree", "-r", "-z", "--name-only", base).strip("\0").split("\0")
    manifest = {}
    if "package.json" in files:
        ref = base + ":package.json"
        require(int(git(repo, "cat-file", "-s", ref)) <= 4194304, "manifest too large")
        manifest = json.loads(git(repo, "cat-file", "blob", ref), object_pairs_hook=unique)
    require(head(repo) == base, "HEAD moved during inventory")
    return dict(repo=str(repo), head=base, git=git(repo, "--version"),
                python=sys.version.split()[0], freeBytes=shutil.disk_usage(repo).free,
                cli="shim" if shim else "unverified" if cli else "missing", **conventions(files, manifest),
                tools={t: bool(shutil.which(t)) for t in ("node","npm","pnpm","yarn","bun","docker")},
                unverified=["cliCapabilities", "models", "credentials", "isolation", "processCleanup"])


def paths(plan):
    seen = {}
    for name in plan["scope"] + [p for t in plan["tasks"] for p in t["reads"] + t["writes"]]:
        parts = name.split("/")
        require(not re.search(r'[\\:*?"<>|\[\]\x00-\x1f]', name) and all(
            part and not part.endswith((" ", ".")) and part.casefold() != ".git"
            and not PureWindowsPath(part).is_reserved() for part in parts), "unsafe path: " + name)
        for i in range(1, len(parts)+1):
            prefix = "/".join(parts[:i])
            require(seen.setdefault(prefix.casefold(), prefix) == prefix, "case alias: " + name)
    names = sorted(seen.values())
    for name in names:
        if "/" in name:
            require(name.rsplit("/", 1)[0] not in plan["scope"], "scope directory: " + name)


def graph(plan):
    paths(plan)
    tasks = plan["tasks"]
    deps = {t["id"]: set(t["after"]) for t in tasks}
    ac = {a["id"]: a["check"] for a in plan["acceptance"]}
    require(len(deps) == len(tasks) and len(ac) == len(plan["acceptance"]), "duplicate ID")
    providers = dict.fromkeys(plan["baseline"])
    owners = {}
    scope = set(plan["scope"])
    for t in tasks:
        key = t["id"]
        require(set(t["writes"]) <= scope, key + ": outside scope")
        require(t["owns"] or t["contributesTo"], key + ": unmapped task")
        require(set(t["contributesTo"]) <= ac.keys(), key + ": unknown contribution")
        for item in t["owns"]:
            require(item not in owners and item in ac and ac[item] in t["checks"],
                    key + ": invalid owner/check for " + item)
            owners[item] = key
        for output in t["provides"]:
            require(output not in providers, "ambiguous producer: " + output)
            providers[output] = key
    require(owners.keys() == ac.keys(), "missing coverage: " + str(sorted(ac.keys() - owners.keys())))
    for t in tasks:
        edges = deps[t["id"]]
        require(edges <= deps.keys(), "unknown dependencies: " + str(sorted(edges - deps.keys())))
        for key in t["requires"]:
            require(key in providers, "missing contract: " + key)
            if providers[key]:
                edges.add(providers[key])
    ancestors = {}
    for key in TopologicalSorter(deps).static_order():
        ancestors[key] = deps[key].union(*(ancestors[p] for p in deps[key]))
    for t in tasks:
        for item in t["contributesTo"]:
            require(t["id"] in ancestors[owners[item]], f"{item}: contribution not upstream")
    return deps


def preview(plan, slots):
    require(1 <= slots <= 64, "slots must be 1..64")
    validate_schema(plan, SPEC / "protocol.schema.json", "plan")
    require(len(plan["tasks"]) <= 1000, "preview limit: 1000 tasks")
    deps = graph(plan)
    locks = {}
    for task in plan["tasks"]:
        access = {"file:"+p: "read" for p in task["reads"]}
        access.update({"file:"+p: "write" for p in task["writes"]})
        for r in task["resources"]:
            key = "resource:" + r["key"]
            require(key not in access, "duplicate resource: " + key)
            access[key] = r["mode"]
        locks[task["id"]] = access
    conflicts = {}
    for a, b in combinations(sorted(deps), 2):
        shared = [k for k in locks[a].keys() & locks[b].keys()
                  if "write" in (locks[a][k], locks[b][k])]
        if shared:
            conflicts[a,b] = sorted(shared)
    done, batches = set(), []
    while len(done) < len(deps):
        batch = []
        for key in sorted(deps.keys() - done):
            if deps[key] <= done and all((x,key) not in conflicts for x in batch):
                batch.append(key)
                if len(batch) == slots:
                    break
        require(batch, "no schedulable task")
        batches.append(batch)
        done.update(batch)
    return dict(dependencies={k:sorted(v) for k,v in deps.items()},
                exclusions=[dict(pair=[a,b], keys=v) for (a,b),v in conflicts.items()],
                simulatedBatches=batches, owners={a:t["id"] for t in plan["tasks"] for a in t["owns"]})

def check_inputs(plan, digest, repo, design_path, policy_path):
    design, source_hash = load(design_path)
    validate_schema(design, DESIGN)
    require(design["status"] == "approved", "design not approved")
    require(plan["design"] == dict(designId=design["designId"], revision=design["revision"],
                                   digest=source_hash), "design binding mismatch")
    evidence = [e["id"] for e in design["evidence"]]
    ids = evidence + [d["id"] for d in design["decisions"]]
    require(len(ids) == len(set(ids)), "duplicate design source")
    for op in design.get("apiIntegrations", []):
        require(set(op["evidenceIds"]) <= set(evidence), "unknown API evidence")
    refs = {a["source"] for a in plan["acceptance"]}
    refs.update(x for t in plan["tasks"] for x in t["sources"])
    require(refs <= set(ids), "unknown source: " + str(sorted(refs - set(ids))))
    policy, _ = load(policy_path)
    require(policy.get("repo") == str(repo) and policy.get("planHash") == digest
            and policy.get("designDigest") == source_hash, "policy binding mismatch")
    for field in ("scope", "checks"):
        require(isinstance(policy.get(field), list) and all(isinstance(x, str) for x in policy[field]),
                "invalid policy " + field)
    require(set(plan["scope"]) <= set(policy["scope"]), "scope not authorized")
    checks = set(plan["finalChecks"]).union(*(t["checks"] for t in plan["tasks"]))
    require(checks <= set(policy["checks"]), "unregistered checks: " + str(sorted(checks-set(policy["checks"]))))
    base = head(repo)
    require(base == plan["baseSha"], "base differs from current HEAD")
    tree = {}
    for record in git(repo, "ls-tree", "-r", "-t", "-z", base).split("\0"):
        if record:
            meta, name = record.split("\t", 1)
            tree.setdefault(name.casefold(), []).append((name, meta.split()[0]))
    deps = graph(plan)
    ancestors = {}
    for key in TopologicalSorter(deps).static_order():
        ancestors[key] = deps[key].union(*(ancestors[p] for p in deps[key]))
    scope = set(plan["scope"])
    refs = scope.union(*(t["reads"] for t in plan["tasks"]))
    for name in sorted(refs):
        parts = name.split("/")
        for i in range(1, len(parts)+1):
            prefix = "/".join(parts[:i])
            entries = tree.get(prefix.casefold(), [])
            if entries:
                require(len(entries) == 1 and entries[0][0] == prefix, "base alias: " + prefix)
                allowed = ("040000",) if i < len(parts) else ("100644", "100755")
                require(entries[0][1] in allowed, "non-regular base path: " + prefix)
            local = repo / prefix
            require(not local.is_symlink() and local.resolve() == local, "linked path: " + prefix)
            if local.exists():
                require(bool(entries) and (local.is_dir() if i < len(parts) else local.is_file()),
                        "unexpected local path: " + prefix)
        if not entries:
            writers = {t["id"] for t in plan["tasks"] if name in t["writes"]}
            for task in plan["tasks"]:
                if name in task["reads"]:
                    require(writers & ancestors[task["id"]], f"{task['id']}: missing upstream file {name}")
    require(head(repo) == base, "HEAD moved during validation")
    return design, policy


def source_command(args, output):
    import implementation_workers as adapter
    import implementation_preferences as prefs
    from implementation_source import Source

    repo = args.repo.resolve(strict=True)
    plan, digest = load(args.plan)
    resume = args.command == "source-resume"
    check_only = args.command == "source-check"
    require(not args.policy.resolve(strict=True).is_relative_to(repo), "store policy outside target repo")
    validate_schema(plan, SPEC / "protocol.schema.json", "plan")
    design, policy = check_inputs(plan, digest, repo, args.design, args.policy)
    prefs.allowed_roles(policy)
    overrides = any(getattr(args, k) is not None for k in
                    ("model", "verifier_model", "reviewer_model", "max_concurrency", "launch_interval"))
    if resume:
        root = args.root.absolute()
        output.update(root=str(root), unsettled=len(list(root.glob("active-*"))))
        settings = lab.identify(root)[2]
        require(settings.get("worker") == "source", "not a source run")
        args.slots, args.repairs = settings["slots"], settings["repairs"]
        if "selection" in settings:
            require(not overrides, "resume uses the original dispatch settings")
            selection = settings["selection"]
            require((selection["slots"], selection["repairs"]) == (args.slots, args.repairs),
                    "inconsistent resume settings")
        else:
            selection = prefs.defaults(policy, args)
    else:
        output["mode"] = ("unattended" if args.unattended else "interactive" if args.interactive or args.preferences
                          else "settings" if args.settings else "defaults")
        overrides |= args.slots is not None or args.repairs is not None
        require(not overrides or not (args.settings or args.interactive or args.preferences),
                "do not mix individual overrides with settings or preference selection")
        require(not args.remember or args.settings, "--remember requires --settings")
        require(not args.interactive or sys.stdin.isatty(), "--interactive requires a terminal")
        if args.settings:
            require(not args.settings.resolve(strict=True).is_relative_to(repo), "store settings outside target repo")
            selection = load(args.settings)[0]
        else:
            selection = prefs.defaults(policy, args)
    prefs.validate(selection, policy)

    def prepare(value):
        report = preview(plan, value["slots"])
        project = Source(repo, plan, digest, report, design, policy, value["repairs"])
        project.selection = value
        output.update(status="source_preflight", planHash=digest, sourceBase=plan["baseSha"],
                      policyHash=project.policy_hash, conventions=project.patterns, selection=value,
                      acceptanceChecks=project.coverage, tddTasks=project.cases,
                      testStrategies=project.strategies, probes=project.probes, **report)
        return project

    project = prepare(selection)
    if not resume and (args.preferences or args.interactive):
        runtime = adapter.probe(adapter.executable(args.cli), True)
        menu = prefs.menu(policy, selection, runtime)
        if check_only:
            output.update(status="needs_confirmation", **menu, **preview(plan, menu["proposal"]["slots"]))
            # The proposed settings have not been confirmed for execution.
            output.pop("selection")
            return
        try:
            selection = prefs.interactive(**menu)
        except prefs.Cancelled:
            output.update(status="cancelled")
            return
        prefs.validate(selection, policy)
        project = prepare(selection)
    if check_only:
        return
    if resume:
        project.check_resume(root, settings)
    workers = adapter.Workers(adapter.executable(args.cli), selection["models"], args.timeout,
                              efforts=selection["efforts"], max_concurrency=selection["max_concurrency"],
                              launch_interval=selection["launch_interval"])
    project.workers, project.cancel = workers, workers.cancel
    require(head(repo) == plan["baseSha"], "target HEAD moved")
    if not resume:
        if args.interactive or args.remember:
            prefs.save(selection, repo)
        root = lab.create(digest, project.report, selection["slots"], project=project)
    output.update(root=str(root), roleModels=selection["models"], roleEfforts=workers.efforts,
                  scheduling=workers.scheduling, sourceReadOnly=True, executionEnabled=True)
    print(f"Source worktrees: {root}", file=sys.stderr, flush=True)
    workers.run(lab, root, project)
    output.update(lab.status(root))


def source_action(output):
    """Machine-readable next step, independent of the terminal language."""
    if output.get("unsettled") and output["status"] not in ("running", "finalizing"):
        return "quarantine"
    return {"needs_confirmation": "confirm_settings", "source_preflight": "run_source",
            "completed": "check_patch", "paused": "resume", "failed": "inspect",
            "blocked": "inspect", "cancelled": "stop", "running": "monitor",
            "finalizing": "monitor", "interrupted": "check_status" if output.get("root") else "stop"
            }.get(output["status"], "inspect")


@logged("implementation", {"runtime", "copilot-lab", "orders-lab",
                           "source", "source-check", "source-resume", "git-lab", "git-resume",
                           "git-status", "cleanup", "run", "resume", "status", "cancel", "doctor", "plan", "validate"})
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("runtime", "copilot-lab", "orders-lab", "source", "source-check", "source-resume"):
        p = commands.add_parser(name)
        p.add_argument("--cli")
        if name in ("source", "source-check", "source-resume"):
            p.add_argument("plan", type=Path)
            for flag in ("repo", "design", "policy"):
                p.add_argument("--" + flag, required=True, type=Path)
            if name == "source-resume":
                p.add_argument("--root", required=True, type=Path)
            else:
                p.add_argument("--slots", type=int, choices=(1, 2, 3))
                mode = p.add_mutually_exclusive_group()
                mode.add_argument("--settings", type=Path, help="external JSON selection")
                mode.add_argument("--unattended", action="store_true", help="ignore interactive preferences")
                p.set_defaults(interactive=False, preferences=False, remember=False)
                if name == "source-check":
                    mode.add_argument("--preferences", action="store_true", help="show authorized choices for chat")
                else:
                    mode.add_argument("--interactive", action="store_true", help="confirm and save in terminal")
                    p.add_argument("--remember", action="store_true", help="save the validated --settings selection")
                p.add_argument("--repairs", type=int, choices=range(4))
        if name == "runtime":
            p.add_argument("--models", action="store_true")
            p.add_argument("--pick", action="store_true", help="select authorized BYOK model and effort candidates")
        else:
            dispatch_settings.add_options(p)
            if name == "orders-lab":
                mode = p.add_mutually_exclusive_group(required=True)
                mode.add_argument("--model")
                mode.add_argument("--offline", action="store_true")
                p.add_argument("--slots", type=int, choices=(1, 2), default=2)
                p.add_argument("--repairs", type=int, choices=range(4), default=1)
            else:
                p.add_argument("--model", required=not name.startswith("source"))
            if not name.startswith("source"):
                p.add_argument("--effort", default="default")
                p.add_argument("--verifier-effort")
                p.add_argument("--reviewer-effort")
            p.add_argument("--verifier-model")
            p.add_argument("--reviewer-model")
            p.add_argument("--timeout", type=int, default=120)
    for name in ("git-lab", "git-resume", "git-status", "cleanup"):
        p = commands.add_parser(name)
        if name in ("git-lab", "git-resume"):
            p.add_argument("plan", type=Path)
        if name != "git-lab":
            p.add_argument("--root", type=Path, required=True)
        else:
            p.add_argument("--slots", type=int, default=2)
            p.add_argument("--conflict", action="store_true")
            p.add_argument("--reject", metavar="TASK")
    for name in ("run", "resume", "status", "cancel"):
        p = commands.add_parser(name)
        p.add_argument("--db", required=True, type=Path)
        if name in ("run", "resume"):
            p.add_argument("plan", type=Path)
            p.add_argument("--simulate", action="store_true", required=True)
        if name == "run":
            p.add_argument("--slots", type=int, default=2)
            p.add_argument("--delay-ms", type=int, default=100)
            p.add_argument("--fail", action="append", default=[], metavar="TASK:COUNT")
        if name == "status":
            p.add_argument("--history", action="store_true")
    for name in ("doctor", "plan", "validate"):
        p = commands.add_parser(name)
        if name != "plan":
            p.add_argument("--repo", type=Path, required=True)
        if name != "doctor":
            p.add_argument("plan", type=Path)
            p.add_argument("--slots", type=int, default=2)
        if name == "validate":
            p.add_argument("--design", type=Path, required=True)
            p.add_argument("--policy", type=Path, required=True)
    args = parser.parse_args()
    output = dict(command=args.command, executionEnabled=False)
    try:
        if args.command in ("source", "source-check", "source-resume"):
            source_command(args, output)
        elif args.command in ("runtime", "copilot-lab", "orders-lab"):
            import implementation_workers as adapter
            offline = getattr(args, "offline", False)
            if offline:
                require(not (args.cli or args.verifier_model or args.reviewer_model or args.effort != "default"
                             or args.verifier_effort or args.reviewer_effort or args.max_concurrency is not None
                             or args.launch_interval is not None), "offline mode cannot use CLI options")
            else:
                command = adapter.executable(args.cli)
            if args.command == "runtime":
                output.update(adapter.probe(command, args.models or args.pick), status="inventory_only", scheduling=dispatch_settings.resolve())
                if args.pick:
                    output["selection"] = adapter.pick(output)
            else:
                models = dict(implementer=args.model, verifier=args.verifier_model or args.model,
                              reviewer=args.reviewer_model or args.model)
                efforts = dict(implementer=args.effort, verifier=args.verifier_effort or args.effort,
                               reviewer=args.reviewer_effort or args.effort)
                workers = None if offline else adapter.Workers(command, models, args.timeout, efforts=efforts,
                                                               max_concurrency=args.max_concurrency, launch_interval=args.launch_interval)
                project = None
                if args.command == "orders-lab":
                    from implementation_orders import Orders
                    project = Orders(workers, preview, args.repairs)
                    root = lab.create(None, None, args.slots, project=project)
                    output.update(plan=str(root / "plan.json"), **project.report)
                else:
                    root = lab.create(adapter.DIGEST, adapter.REPORT, 1, copilot=True)
                output.update(root=str(root), labOnly=True)
                print(f"M4 lab: {root}", file=sys.stderr, flush=True)
                if workers:
                    output.update(runtime=workers.runtime, roleModels=models, roleEfforts=workers.efforts)
                    workers.run(lab, root, project)
                else:
                    lab.drive(root, project.digest, project.report, workers=project, project=project)
                output.update(lab.status(root))
        elif args.command in ("git-lab", "git-resume", "git-status", "cleanup"):
            if args.command == "git-lab":
                plan, digest = load(args.plan)
                report = preview(plan, args.slots)
                root = lab.create(digest, report, args.slots, args.conflict, args.reject)
            else:
                root = args.root.absolute()
            output.update(root=str(root), realGit=True, simulation=True)
            if args.command == "git-resume":
                plan, digest = load(args.plan)
                report = preview(plan, lab.status(root)["settings"]["slots"])
            if args.command in ("git-lab", "git-resume"):
                print(f"M3 lab: {root}", file=sys.stderr, flush=True)
                lab.drive(root, digest, report)
            if args.command == "cleanup":
                output["removed"] = lab.cleanup(root)
            output.update(lab.status(root))
        elif args.command in ("run", "resume", "status", "cancel"):
            if args.command in ("run", "resume"):
                plan, digest = load(args.plan)
                if args.command == "run":
                    report = preview(plan, args.slots)
                    require(1 <= args.delay_ms <= 60000, "delay-ms must be 1..60000")
                    failures = {}
                    for spec in args.fail:
                        key, _, count = spec.partition(":")
                        require(key in report["dependencies"] and count in ("1","2","3","4"),
                                "expected known TASK:COUNT with count 1..4")
                        failures[key] = int(count)
                    settings = dict(slots=args.slots, delayMs=args.delay_ms, failures=failures)
                    ledger.initialize(args.db, digest, report["dependencies"], settings)
                else:
                    report = preview(plan, ledger.info(args.db)["settings"]["slots"])
                ledger.drive(args.db, digest, report)
            elif args.command == "cancel":
                ledger.cancel(args.db)
            output.update(ledger.info(args.db, getattr(args, "history", False)))
        elif args.command == "doctor":
            output.update(doctor(args.repo.resolve(strict=True)))
            output["status"] = "inventory_only"
        else:
            require(1 <= args.slots <= 64, "slots must be 1..64")
            plan, digest = load(args.plan)
            output.update(planHash=digest)
            report = preview(plan, args.slots)
            if args.command == "validate":
                check_inputs(plan, digest, args.repo.resolve(strict=True), args.design, args.policy)
                output["status"] = "needs_independent_review"
            else:
                output["status"] = "preview_only"
            output.update(report)
    except KeyboardInterrupt:
        event("interrupted")
        output.update(status="interrupted")
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, OverflowError, subprocess.SubprocessError, sqlite3.Error) as exc:
        event("blocked", error_type=type(exc).__name__)
        output.update(status="blocked", error=str(exc))
    if args.command.startswith("source") and output.get("root") and output["status"] in ("blocked", "interrupted"):
        output["unsettled"] = len(list(Path(output["root"]).glob("active-*")))
    if args.command.startswith("source") or (args.command == "git-status" and "deliveryStatus" in output):
        output["nextAction"] = source_action(output)
    event("result", status=output["status"])
    print(json.dumps(output, ensure_ascii=True, indent=2))
    return int(output["status"] in ("blocked", "interrupted") or
               (args.command in ("run", "resume", "git-lab", "git-resume", "copilot-lab", "orders-lab", "source", "source-resume") and output["status"] != "completed"))


if __name__ == "__main__":
    sys.exit(main())
