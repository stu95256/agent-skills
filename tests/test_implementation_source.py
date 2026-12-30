"""Source adapter exercises a real, disposable target repository."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from review_byok_fixture import configure_byok, set_efforts
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows/implementation/engine"))
import implementation as engine
import implementation_git as lab
from implementation_source import Source, Repair, branch_review, accept
from test_implementation_workers import make_writable, LocalModel

QUERY, EMPTY, CLIENT = "src/orders/query.ts", "src/orders/empty.js", "src/orders/client.ts"
CODE = {QUERY: "import {get} from './client'\nexport const list = () => get('/orders')\n",
        EMPTY: "export const empty = 'No orders'\n"}


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home, onerror=make_writable)
        self.repo = self.home / "target repo"
        (self.repo / "src/orders").mkdir(parents=True)
        lab.git(self.repo, "init", "--template=", "-b", "main")
        (self.repo / CLIENT).write_bytes(b"export const get = (url: string) => fetch(url)\n")
        (self.repo / QUERY).write_bytes(b"export const list = () => []\n")
        (self.repo / ".env").write_bytes(b"NEVER_SEND_THIS")
        lab.git(self.repo, "add", ".")
        lab.git(self.repo, "commit", "-m", "Baseline")
        (self.repo / CLIENT).write_bytes(b"UNCOMMITTED_CHANGE")
        design, _ = engine.load(engine.DESIGN.parent / "example.json")
        design.update(status="approved", questions=[], approval="test", revision=4, acceptance=["Load orders"])
        self.design = self.home / "design.json"
        self.design.write_text(json.dumps(design))
        plan, _ = engine.load(engine.SPEC / "plan.example.json")
        plan["design"]["digest"] = engine.load(self.design)[1]
        plan.update(tasks=plan["tasks"][:1], scope=[QUERY, EMPTY], baseSha=engine.head(self.repo),
                    acceptance=plan["acceptance"][:1], finalChecks=["AC1", "client", "empty"])
        plan["tasks"][0].update(reads=[CLIENT], writes=plan["scope"], checks=plan["finalChecks"])
        self.plan = self.home / "plan.json"
        self.plan.write_text(json.dumps(plan))
        self.options = dict(approval="isolated-source", planReviewed=True, maxRepairs=1,
                            repo=str(self.repo), planHash=engine.load(self.plan)[1],
                            designDigest=plan["design"]["digest"], scope=plan["scope"],
                            checks=plan["finalChecks"], reads=[CLIENT, QUERY, EMPTY],
                            models=dict.fromkeys(("implementer", "verifier", "reviewer"), "local/fixture"),
                            runners={"AC1": dict(kind="syntax", path=QUERY),
                                     "client": dict(kind="contains", path=QUERY, text="get('/orders')"),
                                     "empty": dict(kind="syntax", path=EMPTY)})
        self.policy = self.home / "policy.json"
        self.policy.write_text(json.dumps(self.options))
        self.args = [str(self.plan), "--repo", str(self.repo), "--design", str(self.design),
                     "--policy", str(self.policy)]

    def project(self):
        plan, digest = engine.load(self.plan)
        design, policy = engine.check_inputs(plan, digest, self.repo, self.design, self.policy)
        return Source(self.repo, plan, digest, engine.preview(plan, 2), design, policy, 1)

    def verify(self, result):
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(result["projectChecks"]), 3)
        self.assertEqual(result["projectChecks"][-1]["sha"], result["integrationHead"])
        patch = Path(result["patch"])
        lab.git(self.repo, "apply", "--check", str(patch))
        self.assertEqual(lab.git(self.repo, "status", "--porcelain"), " M " + CLIENT)
        self.assertEqual((self.repo / CLIENT).read_bytes(), b"UNCOMMITTED_CHANGE")
        self.assertNotIn("NEVER_SEND_THIS", patch.read_text())
        self.assertIn("No orders", patch.read_text())

    def test_project(self):
        project = self.project()
        project.cancel = threading.Event()
        project.workers = self
        root = lab.create(None, None, 2, project=project)
        self.addCleanup(shutil.rmtree, root, onerror=make_writable)
        lab.drive(root, project.digest, project.report, workers=project, project=project)
        self.verify(lab.status(root))
        (root / "changes.patch").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "patch changed"):
            lab.status(root)

    def test_resume_and_deep_review(self):
        set_efforts(configure_byok(self, "one"), one=["high", "low"])
        self.options["models"] = dict.fromkeys(("implementer", "verifier", "reviewer"), "local/one")
        self.options["efforts"] = dict(verifier="low", reviewer="high")
        self.options["branchScopes"] = [dict(skill="code-review-and-quality", paths=[QUERY, EMPTY], context=[CLIENT])]
        self.policy.write_text(json.dumps(self.options))
        project = self.project()
        project.cancel, project.workers = threading.Event(), self
        root = lab.create(None, None, 2, project=project)
        self.addCleanup(shutil.rmtree, root, onerror=make_writable)

        def interrupt(stage, row):
            if stage == "after-update":
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            lab.drive(root, project.digest, project.report, interrupt, workers=project, project=project)
        moved = lab.status(root)["integrationHead"]
        project = self.project()
        project.cancel, project.workers = threading.Event(), self
        settings = lab.identify(root)[2]
        with self.assertRaisesRegex(ValueError, "authorization"):
            project.check_resume(root, dict(settings, policyHash="bad"))
        (root / "active-test").touch()
        with self.assertRaisesRegex(ValueError, "quarantine"):
            project.check_resume(root, settings)
        (root / "active-test").unlink()
        lab.drive(root, project.digest, project.report, workers=project, project=project)
        state = lab.status(root)
        self.verify(state)
        self.assertEqual(moved, state["integrationHead"])
        self.assertEqual(len(state["queue"]), 1)
        self.assertEqual(state["deliveryStatus"], "awaiting_branch_review")
        with self.assertRaisesRegex(ValueError, "different review snapshot"):
            accept(root, {"snapshot": {}})
        command = [sys.executable, str(Path(__file__).resolve().with_name("fake_copilot.py"))]
        result = branch_review(root, self.options, command, 60)
        self.assertEqual(result["status"], "approved", result)
        self.assertEqual(lab.status(root)["deliveryStatus"], "approved")

    def test_committed_conventions(self):
        (self.repo / "package.json").write_text('{"scripts":{"test":"vitest","start":"vite"}}')
        (self.repo / "pnpm-lock.yaml").touch()
        lab.git(self.repo, "add", "package.json", "pnpm-lock.yaml")
        lab.git(self.repo, "commit", "-m", "Package metadata")
        (self.repo / "package.json").write_text("invalid locally")
        observed = engine.doctor(self.repo)
        self.assertEqual(observed["packageManager"], "pnpm")
        self.assertEqual(observed["checkCandidates"], ["test"])
        self.assertIn(CLIENT, [p["path"] for p in observed["apiCandidates"]])

    @unittest.skipUnless(os.getenv("M4_DOCKER_IMAGE"), "optional local Linux container")
    def test_real_package(self):
        project = self.project()
        rule = dict(kind="package", script="test", image=os.environ["M4_DOCKER_IMAGE"])
        manifest = json.dumps(dict(packageManager="npm", scripts={"test": "node test.mjs"}))
        project.seed_files["package.json"] = manifest
        project.names.update(["package.json", "test.mjs"])
        (self.repo / "package.json").write_text(manifest)
        (self.repo / "test.mjs").write_text("import fs from 'node:fs'; if(fs.existsSync('.git') || fs.existsSync('.env')) process.exit(1)")
        project.package_preflight(rule)
        self.assertTrue(project.package(self.repo, rule))
        (self.repo / "test.mjs").write_text("process.exit(1)")
        self.assertFalse(project.package(self.repo, rule))

    def ask(self, role, context, content, *, project):
        self.assertNotIn("UNCOMMITTED_CHANGE", json.dumps(project))
        self.assertNotIn("NEVER_SEND_THIS", json.dumps(project))
        self.assertIn("fetch(url)", project["inputs"][CLIENT])
        return (CODE if role == "implementer" else "PASS"), json.dumps(dict(role=role))

    def test_policy_and_scope(self):
        p = self.project()
        with self.assertRaisesRegex(ValueError, "scope"):
            p.normalize("T1", {**CODE, "../other.js": "unexpected"})
        with self.assertRaisesRegex(ValueError, "models"):
            p.authorize({})
        with self.assertRaises(Repair):
            p.test(self.repo, ["client"])
        (self.repo / QUERY).write_text("export const list = (")
        with self.assertRaises(Repair):
            p.test(self.repo, ["AC1"])
        self.options["reads"].remove(CLIENT)
        self.policy.write_text(json.dumps(self.options))
        with self.assertRaisesRegex(ValueError, "read authorization"):
            self.project()

    def test_package_boundary(self):
        project = self.project()
        project.seed_files["package.json"] = json.dumps(dict(packageManager="pnpm@10", scripts={"test": "vitest"}))
        rule = dict(kind="package", script="test", image="example/ui@sha256:" + "a" * 64)
        with patch("implementation_source.shutil.which", return_value=None), self.assertRaisesRegex(ValueError, "Docker"):
            project.package_preflight(rule)
        with patch("implementation_source.shutil.which", return_value="docker"), patch("subprocess.run") as run:
            run.return_value.returncode = 0
            project.package_preflight(rule)
            self.assertTrue(project.package(self.repo, rule))
            argv = run.call_args.args[0]
            for flag in ("--network=none", "--pull=never", "--read-only", "--cap-drop=ALL"):
                self.assertIn(flag, argv)
            self.assertNotIn(str(self.repo), " ".join(argv))
            self.assertEqual(argv[-4:], ["pnpm", rule["image"], "run", "test"])
            run.return_value.returncode = 1
            self.assertFalse(project.package(self.repo, rule))
            run.return_value.returncode = 125
            with self.assertRaisesRegex(ValueError, "launch failed"):
                project.package(self.repo, rule)

    def test_preflight_command(self):
        proc = subprocess.run([sys.executable, engine.__file__, "source-check", *self.args], capture_output=True)
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], "source_preflight", result)
        self.assertFalse(result["executionEnabled"])
        self.assertNotIn("root", result)

    @unittest.skipUnless(os.getenv("M4_TEST_SOURCE_CLI"), "optional source CLI")
    def test_real_source(self):
        self.options["efforts"] = dict(implementer="low", verifier="high", reviewer="high")
        self.options["branchScopes"] = [dict(skill="code-review-and-quality", paths=[QUERY, EMPTY], context=[CLIENT])]
        self.policy.write_text(json.dumps(self.options))
        config = self.home / ".copilot/providers.json"
        config.parent.mkdir()
        with ThreadingHTTPServer(("127.0.0.1", 0), LocalModel) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            config.write_text(json.dumps(dict(
                providers=[dict(name="local", type="openai", baseUrl=f"http://127.0.0.1:{server.server_port}/v1")],
                models=[dict(provider="local", id="fixture", maxPromptTokens=64000, maxOutputTokens=4096,
                             capabilities=dict(supports=dict(reasoning_effort=["low", "high"])))])))
            config.chmod(0o600)
            env = dict(os.environ, USERPROFILE=str(self.home), HOME=str(self.home),
                       COPILOT_PROVIDERS_CONFIG=str(config), NO_PROXY="127.0.0.1")
            try:
                proc = subprocess.run([sys.executable, engine.__file__, "source", *self.args,
                                       "--model", "local/fixture", "--cli", os.environ["M4_TEST_SOURCE_CLI"]],
                                      capture_output=True, env=env, timeout=650)
                result = json.loads(proc.stdout)
                if result.get("root"):
                    self.addCleanup(shutil.rmtree, Path(result["root"]), onerror=make_writable)
                self.verify(result)
                review = subprocess.run([sys.executable, engine.__file__, "source-review", "--root", result["root"],
                                         "--policy", str(self.policy), "--cli", os.environ["M4_TEST_SOURCE_CLI"]],
                                        capture_output=True, env=env, timeout=650)
                decision = json.loads(review.stdout)
                self.assertEqual(decision["status"], "approved", decision)
            finally:
                server.shutdown()
