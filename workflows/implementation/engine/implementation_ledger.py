"""Single-host simulation ledger. No worker may write to the database."""
import json
import sqlite3
import threading
import time
import uuid
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing, contextmanager

TAG = 0x46563201
SCHEMA = """
CREATE TABLE run (digest TEXT, settings TEXT, status TEXT);
CREATE TABLE tasks (id TEXT PRIMARY KEY, state TEXT, attempt INTEGER DEFAULT 0,
                    failures INTEGER DEFAULT 0, ready_since INTEGER);
CREATE TABLE attempts (id TEXT, number INTEGER, token TEXT UNIQUE, outcome TEXT,
                       PRIMARY KEY(id, number));
CREATE TABLE leases (id TEXT PRIMARY KEY, token TEXT UNIQUE);
CREATE TABLE events (seq INTEGER PRIMARY KEY, task TEXT, attempt INTEGER,
                     state TEXT, detail TEXT, at REAL);
"""


@contextmanager
def connect(path, write=False, *, tag=TAG):
    uri = path.resolve(strict=True).as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA application_id").fetchone()[0] != tag:
            raise ValueError("incompatible ledger")
        yield db


class ControllerBusy(ValueError):
    pass


@contextmanager
def controller(path):
    # A separate SQLite write lock survives individual ledger commits and
    # is released by the OS on controller death. Never unlink this sidecar.
    lock = str(path.resolve()) + ".controller"
    with closing(sqlite3.connect(lock, timeout=0, isolation_level=None)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise ControllerBusy("controller lock unavailable") from exc
        yield


def initialize(path, digest, deps, settings, *, tag=TAG, extra_schema=""):
    path.touch(exist_ok=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("BEGIN IMMEDIATE;" + SCHEMA + extra_schema)
        db.execute("INSERT INTO run VALUES (?, ?, 'paused')", (digest, json.dumps(settings)))
        db.executemany("INSERT INTO tasks(id,state) VALUES (?, 'pending')", [(k,) for k in deps])
        db.execute(f"PRAGMA application_id={tag}")


def info(path, history=False, *, tag=TAG):
    with connect(path, tag=tag) as db:
        db.execute("BEGIN")
        run = db.execute("SELECT * FROM run").fetchone()
        result = dict(status=run["status"], planHash=run["digest"], simulation=True,
                      settings=json.loads(run["settings"]),
                      tasks=[dict(r) for r in db.execute("SELECT id,state,attempt,failures FROM tasks ORDER BY id")])
        if history:
            result["events"] = [dict(r) for r in db.execute("SELECT * FROM events ORDER BY seq")]
        return result


def move(db, key, state, detail=""):
    db.execute("UPDATE tasks SET state=? WHERE id=?", (state, key))
    db.execute("INSERT INTO events(task,attempt,state,detail,at) SELECT id,attempt,?,?,? FROM tasks WHERE id=?",
               (state, detail, time.time(), key))


def release(db, key, outcome):
    db.execute("UPDATE attempts SET outcome=? WHERE token=(SELECT token FROM leases WHERE id=?)",
               (outcome, key))
    db.execute("DELETE FROM leases WHERE id=?", (key,))


def cancel(path):
    with connect(path, True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE run SET status='cancelling' WHERE status IN ('running','paused')")
    # An active controller drains its own workers. If it crashed, finalize here.
    try:
        with controller(path), connect(path, True) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if state(db) == "cancelling":
                stop(db, "cancelled")
    except ControllerBusy:
        pass


def state(db):
    return db.execute("SELECT status FROM run").fetchone()[0]


def stop(db, reason):
    for row in db.execute("SELECT id FROM leases").fetchall():
        key = row["id"]
        release(db, key, reason)
        move(db, key, "pending", reason)
    db.execute("UPDATE run SET status=?", (reason,))


def finish(db, key, token, outcome):
    # Only the current lease on a running task may emit a transition.
    active = db.execute("""SELECT 1 FROM tasks JOIN leases USING(id)
                          WHERE id=? AND state='running' AND token=?""", (key, token)).fetchone()
    if not active or state(db) != "running":
        return False
    if outcome == "ok":
        for phase in ("verifying", "reviewing", "approved", "integrating", "integrated"):
            move(db, key, phase, "simulated")
    else:
        db.execute("UPDATE tasks SET failures=failures+1 WHERE id=?", (key,))
        count = db.execute("SELECT failures FROM tasks WHERE id=?", (key,)).fetchone()[0]
        move(db, key, "failed" if count >= 4 else "pending", outcome)
    release(db, key, outcome)
    return True


def claim(db, deps, conflicts, slots):
    rows = db.execute("SELECT * FROM tasks ORDER BY id").fetchall()
    done = {r["id"] for r in rows if r["state"] == "integrated"}
    active = {r["id"] for r in rows if r["state"] == "running"}
    for r in rows:
        key = r["id"]
        if r["state"] == "pending" and deps[key] <= done:
            move(db, key, "ready")
            db.execute("UPDATE tasks SET ready_since=last_insert_rowid() WHERE id=?", (key,))
    claims = []
    for r in db.execute("SELECT * FROM tasks WHERE state='ready' ORDER BY ready_since,id").fetchall():
        if len(active) >= slots:
            break
        key = r["id"]
        if conflicts[key] & active:
            continue
        token = uuid.uuid4().hex
        db.execute("UPDATE tasks SET attempt=attempt+1 WHERE id=?", (key,))
        db.execute("INSERT INTO leases VALUES(?,?)", (key, token))
        db.execute("INSERT INTO attempts VALUES(?,?,?,'running')", (key, r["attempt"] + 1, token))
        move(db, key, "running")
        claims.append((key, token, r["failures"]))
        active.add(key)
    return claims


def mock_worker(stop_event, delay, fail):
    if stop_event.wait(delay / 1000):
        return "interrupted"
    return "mock_failure" if fail else "ok"


def drive(path, digest, report, worker=mock_worker):
    deps = {k:set(v) for k,v in report["dependencies"].items()}
    conflicts = {k:set() for k in deps}
    for item in report["exclusions"]:
        a, b = item["pair"]
        conflicts[a].add(b)
        conflicts[b].add(a)
    with controller(path), connect(path, True) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM run").fetchone()
            if row["digest"] != digest:
                raise ValueError("resume requires identical plan bytes")
            settings = json.loads(row["settings"])
            if state(db) not in ("paused", "running", "cancelled", "cancelling"):
                raise ValueError("terminal ledger, use a new run")
            if state(db) == "cancelling":
                stop(db, "cancelled")
                return
            # Safe ONLY for in-process mock threads under an exclusive controller lock.
            stop(db, "interrupted")
            db.execute("UPDATE run SET status='running'")
        pending = {}
        halt = threading.Event()
        with ThreadPoolExecutor(max_workers=settings["slots"]) as pool:
            try:
                while True:
                    with db:
                        db.execute("BEGIN IMMEDIATE")
                        if state(db) == "cancelling":
                            halt.set()
                            # The finally block drains the threads before releasing leases.
                            return
                        for future in list(pending):
                            if future.done():
                                key, token = pending.pop(future)
                                finish(db, key, token, future.result())
                        jobs = claim(db, deps, conflicts, settings["slots"])
                        if not jobs and not pending:
                            for row in db.execute("SELECT id FROM tasks WHERE state='pending'").fetchall():
                                move(db, row["id"], "blocked", "dependency failed")
                            failed = db.execute("SELECT 1 FROM tasks WHERE state!='integrated'").fetchone()
                            db.execute("UPDATE run SET status=?", ("failed" if failed else "completed",))
                            return
                    for key, token, failures in jobs:
                        f = pool.submit(worker, halt, settings["delayMs"], failures < settings["failures"].get(key, 0))
                        pending[f] = key, token
                    wait(pending, timeout=.05, return_when=FIRST_COMPLETED)
            finally:
                halt.set()
                wait(pending)
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if state(db) in ("running", "cancelling"):
                        stop(db, "cancelled" if state(db) == "cancelling" else "paused")
