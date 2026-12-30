"""Orders plan, isolated worktrees, bounded correction and final acceptance."""
import importlib.util
from pathlib import Path
import shutil
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows/implementation/engine"))
from implementation_orders import Orders
import implementation_git as lab
from test_implementation_workers import make_writable


@unittest.skipUnless(importlib.util.find_spec("jsonschema") and shutil.which("node"),
                     "requires jsonschema and Node.js 18+")
class OrdersTests(unittest.TestCase):
    def setUp(self):
        from implementation import preview, load
        self.project = Orders(None, preview, 1)
        self.root = lab.create(None, None, 2, project=self.project)
        self.addCleanup(shutil.rmtree, self.root, onerror=make_writable)
        plan, digest = load(self.root / "plan.json")
        self.assertEqual(plan["baseSha"], lab.git(self.root / "repo", "rev-parse", "main"))
        self.assertEqual(digest, self.project.digest)
        self.assertEqual(preview(plan, 2)["simulatedBatches"], [["T1"], ["T2", "T3"], ["T4"]])

    def exercise(self, ask):
        project = self.project
        project.ask = ask
        lab.drive(self.root, project.digest, project.report, workers=project, project=project)
        return lab.status(self.root)

    def test_parallel_and_repair(self):
        ask = self.project.ask
        barrier = threading.Barrier(2, timeout=30)

        def exercise(role, ctx, content=""):
            key = ctx["taskId"]
            if role == "implementer" and key in ("T2", "T3") and ctx["attempt"] == 1:
                self.assertIn("query.json", self.project.inputs[key])
                barrier.wait()
                if key == "T2":
                    return '{"initial":"pending","all":"*"}', "wrong initial filter"
            if key == "T2" and ctx["attempt"] == 2:
                self.assertIn("pending", self.project.feedback[key]["previous"])
            return ask(role, ctx, content)
        result = self.exercise(exercise)
        self.assertEqual(result["status"], "completed", result["queue"])
        self.assertTrue(result["simulation"])
        _, parallel, peer, repair, last = result["queue"]
        self.assertEqual(parallel["fork"], peer["fork"])
        self.assertEqual(parallel["phase"], "repair")
        self.assertNotEqual(repair["token"], parallel["token"])
        self.assertEqual(last["candidate"], result["integrationHead"])
        checks = result["projectChecks"]
        self.assertEqual([r["sha"] for r in checks if r["exitCode"]], [parallel["head"]])
        self.assertEqual(checks[-1]["stage"], "final")
        self.assertEqual(checks[-1]["sha"], last["candidate"])
        self.assertEqual(len(checks), 10)
        self.assertEqual({c["checks"][-1]["id"] for c in result["candidates"]},
                         {"AC1", "AC2", "AC3", "AC4"})
        self.assertEqual(lab.git(self.root / "repo", "remote"), "")

    def test_exhausted_repair_blocks_descendants(self):
        result = self.exercise(lambda *_: ('{"collection":"bad","field":"status"}', 'bad response key'))
        self.assertEqual(result["status"], "failed")
        self.assertEqual([r["phase"] for r in result["queue"]], ["repair", "worker_failed"])
        self.assertEqual([r["state"] for r in result["tasks"]], ["failed"] + ["blocked"] * 3)
        self.assertEqual(result["integrationHead"], result["settings"]["initial"])
        self.assertFalse(any(r["stage"] == "final" for r in result["projectChecks"]))
