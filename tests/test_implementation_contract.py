# /// script
# dependencies = ["jsonschema==4.26.0"]
# ///
"""contract checks, including a temporary Git repository. No workers."""
import hashlib
import json
import unittest
import sys
import tempfile
import subprocess
from pathlib import Path

try:
    from jsonschema import Draft202012Validator
except ModuleNotFoundError:
    Draft202012Validator = None

ROOT = Path(__file__).resolve().parents[1] / "workflows/implementation/docs/implementation"


if Draft202012Validator:
    sys.path.insert(0, str(ROOT.parents[1] / "engine"))
    import implementation as engine
    from implementation import graph


@unittest.skipUnless(Draft202012Validator, "Use uv run tests/test_implementation_contract.py")
class Protocol(unittest.TestCase):
    def setUp(self):
        schema = json.loads((ROOT / "protocol.schema.json").read_text(encoding="utf8"))
        Draft202012Validator.check_schema(schema)
        self.valid = Draft202012Validator(schema).is_valid
        raw = (ROOT / "plan.example.json").read_bytes()
        self.plan = json.loads(raw)
        self.identity = dict(planId="orders", revision=1, planHash=hashlib.sha256(raw).hexdigest(),
                             taskId="T2", attempt=1, role="implementer", worktreeId="W2",
                             baseSha="b"*40, inputSnapshot="c"*64)

    def test_ready(self):
        self.assertTrue(self.valid(self.plan))
        deps = graph(self.plan)
        ready = lambda done: {t for t, p in deps.items() if t not in done and p <= done}
        self.assertEqual(ready(set()), {"T1"})
        self.assertEqual(ready({"T1"}), {"T2", "T3"})
        self.assertEqual(ready({"T1", "T2"}), {"T3"})
        self.assertEqual(ready({"T1", "T2", "T3"}), {"T4"})

    def test_invalid_graph(self):
        for patch in (dict(after=["T4"]), dict(after=["X"]), dict(writes=["outside"]),
                      dict(requires=["query.v9"]), dict(provides=["query.v1"]),
                      dict(owns=[], contributesTo=["AC2"]), dict(checks=["AC1"])):
            plan = json.loads(json.dumps(self.plan))
            plan["tasks"][1].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                graph(plan)

    def test_resources(self):
        self.assertEqual(engine.preview(self.plan, 2)["simulatedBatches"][1], ["T2", "T3"])
        for task in self.plan["tasks"][1:3]:
            task["resources"] = [dict(key="orders", mode="read")]
        self.assertEqual(len(engine.preview(self.plan, 2)["simulatedBatches"]), 3)
        self.plan["tasks"][1]["resources"][0]["mode"] = "write"
        self.assertEqual(len(engine.preview(self.plan, 2)["simulatedBatches"]), 4)

    def test_paths_and_input(self):
        for path in ["../a", "src/.Git/config", "C:/x", "/root", "src/Orders/f", "a//b", "x*"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                graph(dict(self.plan, scope=self.plan["scope"] + [path]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            path.write_text('{"id":1,"id":2}', encoding="utf8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                engine.load(path)

    def test_bound_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo = root / "測試 repo"
            repo.mkdir()
            for args in (["init", "-q"], ["-c", "user.name=Test", "-c", "user.email=t@example.invalid",
                                        "-c", "commit.gpgSign=false", "-c", "core.hooksPath=" + str(root / "empty"),
                                        "commit", "--allow-empty", "-qm", "fixture"]):
                subprocess.run(["git", *args], cwd=repo, check=True)
            design = json.loads((engine.DESIGN.parent / "example.json").read_text(encoding="utf8"))
            design.update(status="approved", questions=[], approval="fixture", revision=4,
                          acceptance=[a["expected"] for a in self.plan["acceptance"]])
            source, policy, plan = [root / name for name in ("design", "policy", "plan")]
            source.write_text(json.dumps(design), encoding="utf8")
            digest = engine.load(source)[1]
            self.plan["design"]["digest"] = digest
            self.plan["baseSha"] = engine.head(repo)
            checks = self.plan["finalChecks"] + [a["check"] for a in self.plan["acceptance"]]

            def validate(expected, allowed=checks):
                plan.write_text(json.dumps(self.plan), encoding="utf8")
                policy.write_text(json.dumps(dict(repo=str(repo), planHash=engine.load(plan)[1],
                                                  designDigest=digest, checks=allowed, scope=self.plan["scope"])),
                                  encoding="utf8")
                result = subprocess.run([sys.executable, engine.__file__, "validate", plan, "--repo", repo,
                                         "--design", source, "--policy", policy], capture_output=True, text=True)
                self.assertEqual(result.returncode, int(expected != "needs_independent_review"), result.stderr)
                data = json.loads(result.stdout)
                self.assertIn(expected, data.get("error", data["status"]))
                self.assertFalse(data["executionEnabled"])

            validate("needs_independent_review")
            validate("unregistered checks", [])
            self.plan["tasks"][1]["reads"].append("src/orders/table.ts")
            validate("missing upstream file")
            self.plan["tasks"][1]["reads"].pop()
            self.plan["baseSha"] = "b" * 40
            validate("base differs")
            source.write_bytes(source.read_bytes() + b" ")
            validate("design binding mismatch")
            self.assertEqual(engine.git(repo, "status", "--porcelain"), "")

    def test_packet_and_result(self):
        packet = dict(schemaVersion=2, identity=self.identity, task=self.plan["tasks"][1],
                      evidence=["D1"], skills=[], model="fixture")
        self.assertTrue(self.valid(packet))
        self.assertFalse(self.valid(dict(packet, prTitle="excluded")))
        report = dict(schemaVersion=2, identity=self.identity, status="DONE", issues=[],
                      snapshot="e"*64, changed=packet["task"]["writes"], checks=["AC2"], evidence=["log1"])
        self.assertTrue(self.valid(report))
        for status in ("NEEDS_CONTEXT", "BLOCKED", "DONE_WITH_CONCERNS"):
            self.assertFalse(self.valid(dict(report, status=status)))
            self.assertTrue(self.valid(dict(report, status=status, issues=["explain"])))
        self.assertFalse(self.valid(dict(report, status="INTEGRATED")))
        self.assertFalse(self.valid(dict(report, evidence=[])))
        def current(r):
            return self.valid(r) and r["identity"] == packet["identity"]
        self.assertTrue(current(report))
        self.assertFalse(current(dict(report, identity=dict(self.identity, attempt=2))))

    def test_candidate(self):
        candidate = dict(schemaVersion=2, planHash=self.identity["planHash"], taskId="T2",
                         attempt=1, baseSha="f"*40, taskHead="c"*40, candidateSha="d"*40,
                         checks=[dict(id="integration", sha="d"*40, exitCode=0, evidence="run1")])
        # Simulated preconditions after trusted task review and parent verification.
        def passes(row, live_base):
            return (self.valid(row) and row["baseSha"] == live_base and
                    [item["id"] for item in row["checks"]] == ["integration"] and
                    all(item["sha"] == row["candidateSha"] and item["exitCode"] == 0
                        for item in row["checks"]))
        base = candidate["baseSha"]
        self.assertTrue(passes(candidate, base))
        self.assertFalse(passes(candidate, "a"*40))
        for change in (dict(sha="b"*40), dict(exitCode=1), dict(id="wrong")):
            self.assertFalse(passes(dict(candidate, checks=[dict(candidate["checks"][0], **change)]), base))


if __name__ == "__main__":
    unittest.main()
