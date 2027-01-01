"""Git operations on isolated scratch repositories, including approved source projections."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import implementation_ledger as ledger

TAG = 0x46563301
REF = "refs/heads/integration"
EXTRA = """
CREATE TABLE queue(token TEXT PRIMARY KEY, task TEXT, attempt INTEGER, fork TEXT,
                   head TEXT, base TEXT, candidate TEXT, phase TEXT, evidence TEXT, finished INTEGER);
"""


def check(ok, message):
    if not ok:
        raise ValueError(message)


def git(cwd, *args, merge_tree=False, raw=False):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "SYSTEMDRIVE",
                            "TMP", "TEMP", "TMPDIR", "PATHEXT"}}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_LITERAL_PATHSPECS="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
               GIT_AUTHOR_NAME="M3", GIT_COMMITTER_NAME="M3",
               GIT_AUTHOR_EMAIL="m3@example.invalid", GIT_COMMITTER_EMAIL="m3@example.invalid")
    result = subprocess.run(["git", "-C", str(cwd), "-c", "core.hooksPath=" + os.devnull,
                             "-c", "core.fsmonitor=false", "-c", "core.quotePath=false", *args],
                            env=env, capture_output=True, timeout=45)
    if merge_tree and result.returncode == 1:
        return None
    if result.returncode:
        raise RuntimeError(f"git {args[0]} failed: " + result.stderr.decode("utf8", "replace")[:300])
    return result.stdout if raw else result.stdout.decode("utf8").rstrip("\n")


def create(digest, report, slots, conflict=False, reject=None, *, copilot=False, project=None):
    check(reject is None or reject in report["dependencies"], "unknown rejection task")
    root = Path(tempfile.mkdtemp(prefix="frontend-m3-")).resolve()
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "--template=", "-b", "main")
    (repo / ".gitignore").write_bytes(b".env.local\n")
    if project:
        project.seed(repo)
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Isolated fixture")
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "branch", "integration", base)
    settings = dict(root=str(root), slots=slots, initial=base, conflict=conflict, reject=reject)
    if copilot:
        settings["worker"] = "copilot"
    if project:
        digest, report = project.bind(root, base, slots)
        settings.update(worker=project.mode, repairs=project.repairs)
        if project.mode == "source":
            settings.update(sourceBase=project.plan["baseSha"], policyHash=project.policy_hash)
            if hasattr(project, "selection"):
                settings["selection"] = project.selection
            settings["acceptanceChecks"] = project.coverage
            settings["tddTasks"] = project.cases
            settings["probes"] = project.probes
            settings["testStrategies"] = project.strategies
            settings["providers"] = getattr(project.workers, "providers", {})
    ledger.initialize(root / "run.sqlite", digest, report["dependencies"], settings,
                      tag=TAG, extra_schema=EXTRA)
    return root


def child(root, name):
    path = root / name
    check(path.parent == root and path.resolve() == path and not path.is_symlink(),
          "unexpected linked path")
    return path


def identify(root):
    check(root.is_absolute() and root == root.resolve() and root.parent == Path(tempfile.gettempdir()).resolve()
          and re.fullmatch("frontend-m3-[a-z0-9_]+", root.name), "expected original M3 scratch path")
    path = child(root, "run.sqlite")
    settings = ledger.info(path, tag=TAG)["settings"]
    check(settings["root"] == str(root), "ledger moved")
    repo = child(root, "repo")
    common = child(repo, ".git")
    check(common.is_dir() and Path(git(repo, "rev-parse", "--absolute-git-dir")).samefile(common)
          and git(repo, "rev-parse", "refs/heads/main") == settings["initial"], "fixture changed")
    return path, repo, settings


def status(root):
    path, repo, settings = identify(root)
    result = ledger.info(path, history=bool(settings.get("worker")), tag=TAG)
    result["simulation"] = settings.get("worker") in (None, "orders-offline")
    with ledger.connect(path, tag=TAG) as db:
        result["queue"] = [dict(r) for r in db.execute("SELECT * FROM queue ORDER BY rowid")]
        if "worker" in settings:
            result["projectChecks"] = [json.loads(r["detail"]) for r in result["events"]
                                       if r["state"] == "project_check"]
    result["integrationHead"] = git(repo, "rev-parse", REF)
    result["candidates"] = [
        dict(schemaVersion=2, planHash=result["planHash"], taskId=r["task"],
             attempt=r["attempt"], baseSha=r["base"], taskHead=r["head"],
             candidateSha=r["candidate"],
             checks=[dict(id="fixture-content", sha=r["candidate"],
                          exitCode=int(r["phase"] == "rejected"), evidence=r["evidence"])])
        for r in result["queue"] if r["phase"] in ("integrated", "intent", "rejected")
    ]
    candidates = {r["candidateSha"]: r for r in result["candidates"]}
    for event in result.get("projectChecks", []):
        if event["stage"] == "candidate" and event["sha"] in candidates:
            for name in event["checks"]:
                candidates[event["sha"]]["checks"].append(
                    dict(id=name, sha=event["sha"], exitCode=event["exitCode"], evidence=event.get("runner","node check.mjs")))
    if settings.get("worker") == "source":
        result.update(labOnly=False, sourceReadOnly=True, executionEnabled=True)
        result["deliveryStatus"] = "not_ready"
        result["acceptanceChecks"] = settings.get("acceptanceChecks", {})
        result["tddTasks"] = settings.get("tddTasks", {})
        result["probes"] = settings.get("probes", {})
        result["testStrategies"] = settings.get("testStrategies", {})
        result["redEvidence"] = [json.loads(e["detail"]) for e in result["events"] if e["state"] == "tdd_red"]
        result["behaviorVerified"] = []
        result["behaviorUnverified"] = sorted(result["acceptanceChecks"])
        result["unsettled"] = len(list(root.glob("active-*")))
        result["sessions"] = []
        for event in result["events"]:
            if event["state"] in ("running", "reviewing", "approved") and event["detail"].startswith("{"):
                proof = json.loads(event["detail"])
                if "session" in proof:
                    result["sessions"].append(proof)
        if result["status"] == "completed":
            patch = child(root, "changes.patch")
            final = result["projectChecks"][-1]
            check(final["sha"] == result["integrationHead"] and
                  hashlib.sha256(patch.read_bytes()).hexdigest() == final["patchSha256"],
                  "integration ref or exported patch changed")
            result.update(patch=str(patch), patchSha256=final["patchSha256"])
            if "session" in final["review"]:
                result["sessions"].append(final["review"])
            from implementation_tdd import verify_evidence
            from implementation_strategy import verify_probes
            result["behaviorVerified"] = sorted(verify_evidence(result) + verify_probes(result))
            result["behaviorUnverified"] = sorted(result["acceptanceChecks"].keys() - set(result["behaviorVerified"]))
            result["deliveryStatus"] = "ready"
            result["reviewHandoff"] = dict(repo=str(repo), source=final["sha"], target=settings["initial"])
    result["realGit"] = True
    return result


def workpath(root, token, candidate=False):
    check(re.fullmatch("[0-9a-f]{32}", token), "invalid lease")
    return child(root, ("m-" if candidate else "t-") + token)


def verify_tree(repo, directory, sha, branch=None):
    check(child(directory, ".git").is_file(), "not a linked worktree")
    common = git(directory, "rev-parse", "--path-format=absolute", "--git-common-dir")
    check(Path(common).samefile(repo / ".git"), "wrong repository")
    check(Path(git(directory, "rev-parse", "--show-toplevel")).samefile(directory),
          "wrong checkout")
    check(git(directory, "rev-parse", "HEAD") == sha, "worktree HEAD moved")
    check(git(directory, "rev-parse", "--abbrev-ref", "HEAD") == (branch or "HEAD"),
          "unexpected branch")
    check(not git(directory, "status", "--porcelain", "--ignored", "--untracked-files=all"),
          f"dirty or ignored contents: {directory.name}")
    expected = set(git(repo, "ls-tree", "-r", "-t", "--name-only", "-z", sha).strip("\0").split("\0"))
    pending = [directory]
    while pending:
        parent = pending.pop()
        for path in parent.iterdir():
            if path == directory / ".git":
                continue
            name = path.relative_to(directory).as_posix()
            check(name in expected and child(parent, path.name) == path, "unexpected contents")
            expected.remove(name)
            if path.is_dir():
                pending.append(path)
            else:
                check(path.is_file(), "unexpected file type")
    check(not expected, "missing contents")


def mock_edit(directory, key, conflict):
    # No plan-supplied path, code, script or shell command is executed.
    name = "shared.txt" if conflict else directory.name + ".txt"
    check(not (directory / name).is_symlink(), "linked output")
    (directory / name).write_bytes(key.encode("ascii") + b"\n")
    return name


def record(db, token, **fields):
    assignments = ",".join(k + "=?" for k in fields)
    db.execute("UPDATE queue SET " + assignments + " WHERE token=?", (*fields.values(), token))


def finish(db, row, phase, evidence):
    with db:
        db.execute("BEGIN IMMEDIATE")
        record(db, row["token"], phase=phase, evidence=evidence)
        if phase != "integrated":
            db.execute("UPDATE tasks SET failures=failures+1 WHERE id=?", (row["task"],))
        state = {"integrated": "integrated", "repair": "pending"}.get(phase, "failed")
        ledger.move(db, row["task"], state, evidence)
        db.execute("UPDATE queue SET finished=last_insert_rowid() WHERE token=?", (row["token"],))
        ledger.release(db, row["task"], phase)


def advance(root, repo, db, row, hook):
    base, head, merged = row["base"], row["head"], row["candidate"]
    check(git(repo, "rev-parse", merged + "^@").splitlines() == [base, head],
          "candidate parents differ")
    verify_tree(repo, workpath(root, row["token"], True), merged)
    check(row["evidence"] == "passed:" + merged, "missing candidate proof")
    current = git(repo, "rev-parse", REF)
    if current == base:
        check("branch " + REF not in git(repo, "worktree", "list", "--porcelain").splitlines(),
              "integration branch is checked out")
        hook("before-update", row)
        git(repo, "update-ref", REF, merged, base)
        hook("after-update", row)
    check(git(repo, "rev-parse", REF) == merged, "integration ref diverged")
    finish(db, row, "integrated", row["evidence"])


def project_check(db, project, directory, key, sha, stage):
    required = [project.tasks[key]["writes"][0].split(".")[0]]
    evidence = dict(taskId=key, stage=stage, sha=sha, checks=project.tasks[key]["checks"], exitCode=1)
    try:
        if project.mode == "source":
            evidence["runner"] = "policy"
            evidence["results"] = project.test(directory, evidence["checks"])
        else:
            project.test(directory, required)
        evidence["exitCode"] = 0
    finally:
        db.execute("""INSERT INTO events(task,attempt,state,detail,at)
                      SELECT id,attempt,'project_check',?,strftime('%s','now') FROM tasks WHERE id=?""",
                   (json.dumps(evidence), key))


def integrate(root, repo, db, settings, token, name, hook, *, workers=None, context=None, content=None, project=None):
    row = db.execute("SELECT * FROM queue WHERE token=?", (token,)).fetchone()
    key, fork = row["task"], row["fork"]
    directory = workpath(root, token)
    check(git(directory, "rev-parse", "HEAD") == fork, "task base changed")
    files = content if isinstance(content, dict) else {name: (content if workers else key) + "\n"}
    git(directory, "add", "--", *files)
    check(set(git(directory, "diff", "--cached", "--no-renames", "--name-only").splitlines()) == set(files),
          "scope mismatch")
    git(directory, "commit", "-m", "Implement " + key)
    head = git(directory, "rev-parse", "HEAD")
    record(db, token, head=head)
    verify_tree(repo, directory, head, directory.name)
    check(all((directory / path).read_bytes() == value.encode() for path, value in files.items()),
          "wrong task output")
    if project:
        project_check(db, project, directory, key, head, "task")
        verify_tree(repo, directory, head, directory.name)
    if workers:
        context = dict(context, taskHead=head)
        ledger.move(db, key, "verifying", head)
        _, proof = workers.ask("verifier", context, content)
        ledger.move(db, key, "reviewing", proof)
        _, proof = workers.ask("reviewer", context, content)
        ledger.move(db, key, "approved", proof)
    else:
        ledger.move(db, key, "verifying", "fixture")
        ledger.move(db, key, "reviewing", "mock review")
        ledger.move(db, key, "approved", "fixture only")
    base = git(repo, "rev-parse", REF)
    check(base == last_integrated(db, settings), "unexpected integration ref")
    record(db, token, base=base)
    tree = git(repo, "merge-tree", "--write-tree", base, head, merge_tree=True)
    if tree is None:
        finish(db, row, "conflict", "merge-tree conflict")
        return
    merged = git(repo, "commit-tree", tree, "-p", base, "-p", head, "-m", "Integrate " + key)
    record(db, token, candidate=merged)
    candidate = workpath(root, token, True)
    git(repo, "worktree", "add", "--detach", str(candidate), merged)
    verify_tree(repo, candidate, merged)
    ledger.move(db, key, "integrating", merged)
    if (key == settings["reject"]
            or set(git(repo, "diff", "--no-renames", "--name-only", base, merged).splitlines()) != set(files)
            or any((candidate / path).read_bytes() != value.encode() for path, value in files.items())):
        finish(db, row, "rejected", "failed:" + merged)
        return
    if project:
        project_check(db, project, candidate, key, merged, "candidate")
        verify_tree(repo, candidate, merged)
    # Persist the verified intent before touching the ref. No open transaction here.
    if workers:
        check(not workers.cancel.is_set(), "cancelled before integration")
    record(db, token, phase="intent", evidence="passed:" + merged)
    advance(root, repo, db, db.execute("SELECT * FROM queue WHERE token=?", (token,)).fetchone(), hook)


def last_integrated(db, settings):
    last = db.execute("SELECT candidate FROM queue WHERE phase='integrated' ORDER BY finished DESC").fetchone()
    return last[0] if last else settings["initial"]

def drive(root, digest, report, hook=lambda stage, row: None, *, workers=None, project=None):
    path, repo, settings = identify(root)
    check(settings.get("worker") == (project.mode if project else "copilot" if workers else None),
          "lab worker mismatch")
    deps = {k:set(v) for k,v in report["dependencies"].items()}
    conflicts = {key:set() for key in deps}
    for pair in report["exclusions"]:
        a, b = pair["pair"]
        conflicts[a].add(b)
        conflicts[b].add(a)
    with ledger.controller(path), ledger.connect(path, True, tag=TAG) as db:
        run = db.execute("SELECT * FROM run").fetchone()
        check(run["digest"] == digest, "plan changed")
        source = settings.get("worker") == "source"
        check(run["status"] in (("running", "paused", "finalizing") if source else ("running", "paused")),
              "terminal lab")
        if source:
            project.check_resume(root, settings)
            check(project.probes == settings.get("probes", {}), "probe settings changed during resume")
            check(settings["providers"] == getattr(project.workers, "providers", {}), "provider changed")
            for event in db.execute("SELECT task,detail FROM events WHERE state='tdd_red' ORDER BY seq"):
                project.restore_red(root, event["task"], json.loads(event["detail"]))
            if hasattr(project.workers, "sessions"):
                for event in db.execute("SELECT detail FROM events WHERE state IN ('running','reviewing','approved')"):
                    if event["detail"].startswith("{"):
                        session = json.loads(event["detail"]).get("session")
                        if session:
                            project.workers.sessions.add(session)
            for row in db.execute("SELECT * FROM queue WHERE phase='repair' ORDER BY rowid"):
                if row["head"]:
                    previous = {p: git(repo, "show", row["head"] + ":" + p, raw=True).decode()
                                for p in project.tasks[row["task"]]["writes"]}
                    project.feedback[row["task"]] = dict(previous=previous, finding=row["evidence"])
            for row in db.execute("SELECT * FROM queue WHERE phase='integrated'"):
                git(repo, "merge-base", "--is-ancestor", row["candidate"], REF)
                verify_tree(repo, workpath(root, row["token"], True), row["candidate"])
        for row in db.execute("SELECT * FROM queue WHERE phase='intent'").fetchall():
            advance(root, repo, db, row, hook)
        check(git(repo, "rev-parse", REF) == last_integrated(db, settings), "integration ref moved")
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE queue SET phase='interrupted' WHERE phase='working'")
            ledger.stop(db, "interrupted")
            db.execute("UPDATE run SET status='running'")
        pending = {}
        with ThreadPoolExecutor(max_workers=settings["slots"]) as pool:
            while True:
                if source and workers.cancel.is_set():
                    db.execute("UPDATE run SET status='paused'")
                    return
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    jobs = ledger.claim(db, deps, conflicts, settings["slots"])
                    for key, token, _ in jobs:
                        db.execute("""INSERT INTO queue(token,task,attempt,fork,phase)
                                      SELECT ?,id,attempt,?,'working' FROM tasks WHERE id=?""",
                                   (token, last_integrated(db, settings), key))
                    if not jobs and not pending:
                        for row in db.execute("SELECT id FROM tasks WHERE state='pending'").fetchall():
                            ledger.move(db, row["id"], "blocked", "dependency failed")
                        failed = db.execute("SELECT 1 FROM tasks WHERE state!='integrated'").fetchone()
                        db.execute("UPDATE run SET status=?", ("failed" if failed else
                                   "finalizing" if project else "completed",))
                        break
                for key, token, _ in jobs:
                    directory = workpath(root, token)
                    fork = db.execute("SELECT fork FROM queue WHERE token=?", (token,)).fetchone()[0]
                    git(repo, "worktree", "add", "-b", directory.name, str(directory), fork)
                    if workers:
                        row = db.execute("SELECT * FROM queue WHERE token=?", (token,)).fetchone()
                        context = dict(planHash=digest, taskId=key, attempt=row["attempt"],
                                       worktreeId=directory.name, baseSha=fork)
                        if project:
                            project.prepare(key, directory)
                        if source and key in project.cases:
                            context["phase"] = "red"
                        pending[pool.submit(workers.ask, "implementer", context)] = (row, context)
                        continue
                    pending[pool.submit(mock_edit, directory, key, settings["conflict"])] = token
                wait(pending, return_when=FIRST_COMPLETED)
                for future in list(pending):
                    if source and workers.cancel.is_set():
                        break
                    if not future.done():
                        continue
                    if not workers:
                        integrate(root, repo, db, settings, pending.pop(future), future.result(), hook)
                        continue
                    row, context = pending.pop(future)
                    key, token = row["task"], row["token"]
                    directory = workpath(root, token)
                    name = project.tasks[key]["writes"][0] if project else "button.html"
                    content = ""
                    try:
                        content, proof = future.result()
                        ledger.move(db, key, "running", proof)
                        if source and context.get("phase") == "red":
                            verify_tree(repo, directory, row["fork"], directory.name)
                            proof = project.red(key, directory, content, context)
                            db.execute("INSERT INTO events(task,attempt,state,detail,at) VALUES(?,?,'tdd_red',?,strftime('%s','now'))",
                                       (key, row["attempt"], json.dumps(proof)))
                            if workers.cancel.is_set():
                                break
                            context = dict(context, phase="green")
                            pending[pool.submit(workers.ask, "implementer", context)] = (row, context)
                            continue
                        if source and context.get("phase") == "green":
                            content = project.normalize(key, content, project.production(key))
                        elif project:
                            content = project.normalize(key, content)
                        if project and project.mode == "source":
                            project.write(key, directory, content)
                            if key in project.cases:
                                content = {**content, project.cases[key]["test"]: project.locks[key]["text"]}
                        else:
                            with (directory / name).open("xb") as stream:
                                stream.write(content.encode("utf8") + b"\n")
                        integrate(root, repo, db, settings, token, name, hook,
                                  workers=workers, context=context, content=content, project=project)
                    except ValueError as exc:
                        if db.execute("SELECT phase FROM queue WHERE token=?", (token,)).fetchone()[0] != "working":
                            raise
                        from implementation_workers import Repair
                        if source and workers.cancel.is_set():
                            break
                        failures = db.execute("SELECT failures FROM tasks WHERE id=?", (key,)).fetchone()[0]
                        retry = (project and isinstance(exc, Repair) and failures < project.repairs
                                 and not workers.cancel.is_set())
                        if retry:
                            project.feedback[key] = dict(previous=content, finding=str(exc))
                        finish(db, row, "repair" if retry else "worker_failed", str(exc))
        if ledger.state(db) == "finalizing":
            final_check(root, repo, db, settings, project)


def final_check(root, repo, db, settings, project):
    sha = last_integrated(db, settings)
    token = db.execute("SELECT token FROM queue WHERE candidate=? AND phase='integrated'", (sha,)).fetchone()[0]
    directory = workpath(root, token, True)
    evidence = dict(stage="final", sha=sha, checks=["integration", "review"], exitCode=1)
    try:
        verify_tree(repo, directory, sha)
        if project.mode == "source":
            evidence["checks"] = [*project.plan["finalChecks"], "review"]
            evidence["results"] = project.test(directory, project.plan["finalChecks"])
        evidence["review"] = json.loads(project.final(directory, sha))
        verify_tree(repo, directory, sha)
        check(not project.cancel.is_set() and git(repo, "rev-parse", REF) == sha, "final snapshot changed or cancelled")
        if project.mode == "source":
            evidence["acceptance"] = project.report["owners"]
            evidence["changedFiles"] = sorted(project.writes)
            evidence["patchSha256"] = project.export(root, repo, settings["initial"], sha)
        evidence["exitCode"] = 0
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        if project.mode == "source" and project.cancel.is_set():
            db.execute("UPDATE run SET status='paused'")
            return
        evidence["error"] = str(exc)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO events(task,attempt,state,detail,at) VALUES('final',1,'project_check',?,strftime('%s','now'))",
                   (json.dumps(evidence),))
        db.execute("UPDATE run SET status=?", ("failed" if evidence["exitCode"] else "completed",))


def cleanup(root):
    path, repo, settings = identify(root)
    removed = []
    with ledger.controller(path), ledger.connect(path, True, tag=TAG) as db:
        check(ledger.state(db) == "completed", "only completed labs can be cleaned")
        tip = last_integrated(db, settings)
        check(git(repo, "rev-parse", REF) == tip, "integration ref changed")
        todo = []
        for row in db.execute("SELECT * FROM queue WHERE phase='integrated'"):
            git(repo, "merge-base", "--is-ancestor", row["candidate"], tip)
            for candidate in (True, False):
                directory = workpath(root, row["token"], candidate)
                sha = row["candidate"] if candidate else row["head"]
                if not directory.exists():
                    continue
                branch = None if candidate else directory.name
                verify_tree(repo, directory, sha, branch)
                todo.append((directory, sha, branch))
        for directory, sha, branch in todo:
            verify_tree(repo, directory, sha, branch)
            git(repo, "worktree", "remove", str(directory))
            removed.append(directory.name)
    return removed
