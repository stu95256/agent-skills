# /// script
# dependencies = ["jsonschema==4.26.0"]
# ///
"""M2 isolation, recovery and concurrency tests. Runs only simulated workers."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workflows/implementation/engine"))
import implementation_ledger as ledger

CLI = ROOT / "scripts/implementation.py"
PLAN = ROOT / "workflows/implementation/docs/implementation-v2/plan.example.json"
REPORT = dict(dependencies={"A": [], "B": [], "C": ["A"]}, exclusions=[])


class LedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test 工作.sqlite"

    def init(self, failures=None, slots=2, delay=1, report=REPORT):
        ledger.initialize(self.path, "digest", report["dependencies"],
                          dict(slots=slots, delayMs=delay, failures=failures or {}))

    def test_dynamic_release(self):
        self.init()
        b_started = threading.Event()
        c_started = threading.Event()
        lock = threading.Lock()
        starts = []
        def worker(stop, delay, fail):
            with lock:
                starts.append(1)
                index = len(starts)
            if index == 1:
                self.assertTrue(b_started.wait(3))
            elif index == 2:
                b_started.set()
                self.assertTrue(c_started.wait(3))
            else:
                c_started.set()
            return "ok"
        ledger.drive(self.path, "digest", REPORT, worker)
        self.assertEqual(ledger.info(self.path)["status"], "completed")

    def test_exclusions(self):
        report = dict(REPORT, exclusions=[dict(pair=["A", "B"])])
        self.init(report=report)
        ledger.drive(self.path, "digest", report)
        events = ledger.info(self.path, True)["events"]
        keys = [(e["task"], e["state"]) for e in events]
        self.assertLess(keys.index(("A", "integrated")), keys.index(("B", "running")))

    def test_retries_and_blocked_descendants(self):
        self.init({"A": 4, "B": 1})
        ledger.drive(self.path, "digest", REPORT)
        result = ledger.info(self.path)
        self.assertEqual(result["status"], "failed")
        self.assertEqual([(x["state"], x["attempt"]) for x in result["tasks"]],
                         [("failed", 4), ("integrated", 2), ("blocked", 0)])
        with self.assertRaises(ValueError):
            ledger.drive(self.path, "digest", REPORT)

    def test_crashed_lease_and_duplicate_report(self):
        self.init()
        with ledger.connect(self.path, True) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE run SET status='running'")
            deps = {k:set(v) for k,v in REPORT["dependencies"].items()}
            conflicts = {k:set() for k in deps}
            key, old, _ = ledger.claim(db, deps, conflicts, 1)[0]
            ledger.stop(db, "paused")
            db.execute("UPDATE run SET status='running'")
            claimed = ledger.claim(db, deps, conflicts, 2)
            token = next(t for k,t,_ in claimed if k == key)
            self.assertFalse(ledger.finish(db, key, old, "ok"))
            self.assertTrue(ledger.finish(db, key, token, "ok"))
            self.assertFalse(ledger.finish(db, key, token, "ok"))
        ledger.drive(self.path, "digest", REPORT)
        self.assertEqual(ledger.info(self.path)["tasks"][0]["attempt"], 2)

    def test_hash_and_overwrite_guards(self):
        self.init()
        with self.assertRaises(FileExistsError):
            self.init()
        with self.assertRaisesRegex(ValueError, "identical"):
            ledger.drive(self.path, "wrong", REPORT)
        self.assertEqual(ledger.info(self.path)["status"], "paused")

    def test_interrupt(self):
        self.init(slots=1)
        def interrupt(*args):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            ledger.drive(self.path, "digest", REPORT, interrupt)
        self.assertEqual(ledger.info(self.path)["status"], "paused")
        ledger.drive(self.path, "digest", REPORT)
        self.assertEqual(ledger.info(self.path)["status"], "completed")

    def test_resume_preserves_progress_and_failure_count(self):
        self.init(slots=1)
        count = 0
        def simulate(stop, delay, fail):
            nonlocal count
            count += 1
            if count == 3:
                raise KeyboardInterrupt()
            return "ok" if count == 1 else "mock_failure"
        with self.assertRaises(KeyboardInterrupt):
            ledger.drive(self.path, "digest", REPORT, simulate)
        ledger.cancel(self.path)
        self.assertEqual(ledger.info(self.path)["status"], "cancelled")
        ledger.drive(self.path, "digest", REPORT)
        tasks = ledger.info(self.path)["tasks"]
        self.assertEqual(tasks[0]["attempt"], 1)
        self.assertEqual(tasks[1]["failures"], 1)
        self.assertTrue(all(t["state"] == "integrated" for t in tasks))

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "run with uv")
    def test_cli_crash_cancel_resume(self):
        cmd = [sys.executable, str(CLI)]
        args = [str(PLAN), "--simulate", "--db", str(self.path)]
        def launch_and_wait(command, attempt):
            proc = subprocess.Popen(cmd + command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            def cleanup():
                if proc.poll() is None:
                    proc.kill()
                proc.communicate()
            self.addCleanup(cleanup)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    self.fail(proc.communicate())
                if self.path.exists():
                    try:
                        info = ledger.info(self.path)
                    except ValueError:
                        continue
                    if any(t["state"] == "running" and t["attempt"] == attempt for t in info["tasks"]):
                        return proc
                time.sleep(.02)
            self.fail("timeout waiting for claim")
        proc = launch_and_wait(["run", *args, "--delay-ms", "700"], 1)
        with self.assertRaisesRegex(ValueError, "controller lock"):
            with ledger.controller(self.path):
                self.fail("double controller")
        proc.kill()
        proc.communicate(timeout=5)
        proc = launch_and_wait(["resume", *args], 2)
        ledger.cancel(self.path)
        proc.communicate(timeout=5)
        self.assertEqual(ledger.info(self.path)["status"], "cancelled")
        final = subprocess.run(cmd + ["resume", *args], capture_output=True, timeout=20)
        self.assertEqual(final.returncode, 0, final.stdout)
        result = json.loads(final.stdout)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["tasks"][0]["attempt"], 3)
        self.assertFalse(result["executionEnabled"])


if __name__ == "__main__":
    unittest.main()
