"""M3 integration tests use only new, synthetic lab repositories."""
import shutil
import importlib.util
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows/implementation/engine"))
import implementation_git as lab
import implementation_ledger as ledger


class GitLab(unittest.TestCase):
    def fixture(self, deps, **options):
        self.report = dict(dependencies=deps, exclusions=[])
        self.root = lab.create("d"*64, self.report, 2, **options)
        self.repo = self.root / "repo"
        self.assertEqual(self.root.parent, Path(tempfile.gettempdir()).resolve())
        self.assertTrue(self.root.name.startswith("frontend-m3-"))
        def writable(func, path, exc):
            Path(path).chmod(stat.S_IWRITE | stat.S_IREAD)
            func(path)
        self.addCleanup(shutil.rmtree, self.root, onerror=writable)
        self.initial = lab.git(self.repo, "rev-parse", "main")

    def run_lab(self, **kwargs):
        lab.drive(self.root, "d"*64, self.report, **kwargs)
        self.assertEqual(lab.git(self.repo, "rev-parse", "main"), self.initial)
        return lab.status(self.root)

    def test_isolation_and_cleanup(self):
        self.fixture({"A": [], "B": []})
        info = self.run_lab()
        self.assertEqual(info["status"], "completed")
        self.assertEqual(len(info["candidates"]), 2)
        if importlib.util.find_spec("jsonschema"):
            import implementation as engine
            for item in info["candidates"]:
                engine.validate_schema(item, engine.SPEC / "protocol.schema.json", "candidate")
        rows = sorted(info["queue"], key=lambda r:r["finished"])
        a, b = rows
        self.assertEqual(a["fork"], b["fork"])
        self.assertEqual(b["base"], a["candidate"])
        self.assertEqual(b["candidate"], info["integrationHead"])
        self.assertEqual(lab.git(self.repo, "rev-parse", b["candidate"]+"^2"), b["head"])
        directory = lab.workpath(self.root, b["token"])
        for name in (".env.local", "unknown.txt"):
            file = directory / name
            file.write_bytes(b"keep")
            with self.assertRaisesRegex(ValueError, "dirty"):
                lab.cleanup(self.root)
            self.assertEqual(file.read_bytes(), b"keep")
            file.unlink()
        self.assertEqual(len(lab.cleanup(self.root)), 4)
        self.assertEqual(lab.cleanup(self.root), [])
        self.assertEqual(lab.git(self.repo, "rev-parse", directory.name), b["head"])

    def test_real_conflict(self):
        self.fixture({"A": [], "B": [], "C": ["A","B"]}, conflict=True)
        info = self.run_lab()
        self.assertEqual(info["status"], "failed")
        rows = {r["phase"]:r for r in info["queue"]}
        self.assertEqual(rows["integrated"]["candidate"], info["integrationHead"])
        self.assertIsNone(rows["conflict"]["candidate"])
        self.assertEqual(info["tasks"][-1]["state"], "blocked")
        with self.assertRaises(ValueError):
            lab.cleanup(self.root)

    def test_rejected_candidate(self):
        self.fixture({"A": []}, reject="A")
        info = self.run_lab()
        self.assertEqual(info["integrationHead"], self.initial)
        self.assertEqual(info["queue"][0]["phase"], "rejected")
        self.assertEqual(info["tasks"][0]["failures"], 1)
        self.assertEqual(info["candidates"][0]["checks"][0]["exitCode"], 1)
        self.assertTrue(lab.workpath(self.root, info["queue"][0]["token"], True).is_dir())

    def test_resume_before_and_after_ref(self):
        self.fixture({"A": []})
        def interrupt(stage, row):
            raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.run_lab(hook=interrupt)
        row = lab.status(self.root)["queue"][0]
        self.assertEqual(row["phase"], "intent")
        self.assertEqual(lab.git(self.repo, "rev-parse", lab.REF), self.initial)
        def after(stage, row):
            if stage == "after-update":
                raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.run_lab(hook=after)
        self.assertEqual(lab.git(self.repo, "rev-parse", lab.REF), row["candidate"])
        info = self.run_lab()
        self.assertEqual(info["status"], "completed")
        self.assertEqual(info["integrationHead"], row["candidate"])
        self.assertEqual(len(info["queue"]), 1)
        self.assertEqual(info["tasks"][0]["attempt"], 1)

    def test_changed_base(self):
        self.fixture({"A": []})
        def race(stage, row):
            lab.git(self.repo, "update-ref", lab.REF, row["head"], row["base"])
        with self.assertRaisesRegex(RuntimeError, "update-ref"):
            self.run_lab(hook=race)
        with self.assertRaisesRegex(ValueError, "diverged"):
            self.run_lab()
        with self.assertRaises(ValueError):
            ledger.info(self.root / "run.sqlite")
        with self.assertRaises(ValueError):
            lab.identify(self.repo)
