"""Offline Git and mock-worker study. Uses only a newly created temporary repo."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def run(root):
    first, second = root / "worker A", root / "工作 B"
    repo = root / "source"
    repo.mkdir()
    env = {k: v for k, v in os.environ.items()
           if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE"}}
    env.update(HOME=str(root), USERPROFILE=str(root), TMP=str(root), TEMP=str(root),
               TMPDIR=str(root), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_AUTHOR_NAME="Experiment",
               GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_NAME="Experiment",
               GIT_COMMITTER_EMAIL="test@example.invalid")
    def git(cwd, *args, reject=False):
        result = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, timeout=20)
        if reject == (result.returncode == 0):
            raise RuntimeError((args, result.returncode, result.stderr))
        return result.stdout.decode("utf-8").strip()

    def check(name, condition):
        if not condition:
            raise RuntimeError(name)
        print("PASS", name)

    git(repo, "init", "-b", "main")
    (repo / ".gitignore").write_text(".env.local\nnode_modules/\n")
    (repo / "page.ts").write_text("base")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "fixture")
    base = git(repo, "rev-parse", "HEAD")
    (repo / ".env.local").write_text("fictional")
    (repo / "node_modules").mkdir()
    (repo / "page.ts").write_text("local edits")
    for branch, path in [("task-a", first), ("task-b", second)]:
        git(repo, "worktree", "add", "-b", branch, str(path), base)
    check("base snapshot", all((w / "page.ts").read_text() == "base" for w in (first, second)))
    check("ignored inputs absent", all(not (w / f).exists() for w in (first, second)
                                      for f in (".env.local", "node_modules")))
    git(repo, "worktree", "add", str(root / "duplicate"), "task-a", reject=True)
    check("duplicate checkout rejected", not (root / "duplicate").exists())
    git(first, "config", "--local", "study.marker", "shared")
    check("repository config shared", git(second, "config", "study.marker") == "shared")
    check("branch refs shared", git(second, "rev-parse", "refs/heads/task-a") == base)
    check("index paths distinct", git(first, "rev-parse", "--git-path", "index") !=
          git(second, "rev-parse", "--git-path", "index"))

    code = """from pathlib import Path
import sys, os
assert Path.cwd().samefile(sys.argv[1])
assert os.environ['WORKER_ID'] == sys.argv[2]
Path('page.ts').write_text(sys.argv[2])
"""
    workers = []
    try:
        for path, name in [(first, "A"), (second, "B")]:
            workers.append(subprocess.Popen([sys.executable, "-I", "-c", code, str(path), name],
                                            cwd=path, env=dict(env, WORKER_ID=name)))
        check("mock worker exits", all(w.wait(timeout=10) == 0 for w in workers))
    finally:
        for w in workers:
            if w.poll() is None:
                w.kill()
                w.wait()
    check("same file edits isolated", [(x / "page.ts").read_text() for x in (repo, first, second)]
          == ["local edits", "A", "B"])
    git(first, "add", "page.ts")
    check("staging isolated", git(first, "diff", "--cached", "--name-only") == "page.ts"
          and not git(second, "diff", "--cached", "--name-only"))
    git(repo, "worktree", "remove", str(second), reject=True)
    check("dirty removal refused", (second / "page.ts").read_text() == "B")
    for w in (first, second):
        git(w, "commit", "-am", "mock worker")
    result = subprocess.run(["git", "merge-tree", "--write-tree", "task-a", "task-b"],
                            cwd=repo, env=env, capture_output=True, timeout=20)
    check("merge conflict detected", result.returncode == 1 and b"page.ts" in result.stdout)
    git(repo, "worktree", "lock", str(first))
    git(repo, "worktree", "remove", str(first), reject=True)
    check("locked removal refused", first.is_dir())
    git(repo, "worktree", "unlock", str(first))
    git(repo, "worktree", "remove", str(first))
    (second / ".env.local").write_text("synthetic leftover")
    check("ignored leftover hidden by status", not git(second, "status", "--porcelain")
          and ".env.local" in git(second, "status", "--porcelain", "--ignored"))
    git(repo, "worktree", "remove", str(second))
    check("ordinary removal discarded ignored file", not second.exists())
    check("branch survives removal", git(repo, "rev-parse", "task-b") != base)
    check("main preserved", git(repo, "rev-parse", "HEAD") == base and
          (repo / "page.ts").read_text() == "local edits")

    # Simulate two package installations linked to the same store object.
    store = root / "package.txt"
    store.write_text("original")
    try:
        os.link(store, root / "module-a")
        os.link(store, root / "module-b")
    except OSError as exc:
        print("SKIP hardlinks", exc.errno)
    else:
        (root / "module-a").write_text("changed")
        check("hardlink in-place write visible to other worker",
              (root / "module-b").read_text() == "changed")

    # A bounded, synthetic child releases itself even if its parent is gone.
    child = "import time,pathlib; time.sleep(0.8); pathlib.Path('late').touch()"
    parent = """import subprocess,sys,time,pathlib
subprocess.Popen([sys.executable, '-I', '-c', sys.argv[1]])
pathlib.Path('ready').touch()
time.sleep(8)
"""
    import time
    proc = subprocess.Popen([sys.executable, "-I", "-c", parent, child], cwd=root, env=env)
    def wait_file(name):
        deadline = time.monotonic() + 5
        while not (root / name).exists() and time.monotonic() < deadline:
            time.sleep(.02)
        return (root / name).exists()
    try:
        if not wait_file("ready"):
            raise RuntimeError("mock process startup failed")
        try:
            proc.wait(timeout=.05)
        except subprocess.TimeoutExpired:
            check("timeout alone leaves worker alive", proc.poll() is None)
        else:
            raise RuntimeError("expected timeout")
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
    check("child wrote after parent exited", not (root / "late").exists() and wait_file("late"))

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="worktree-study-") as tmp:
        run(Path(tmp).resolve())
