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
import implementation_preferences as prefs
import implementation_git as lab
from implementation_source import Source, Repair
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
        self.assertEqual(result["deliveryStatus"], "ready")
        self.assertEqual(engine.source_action(result), "check_patch")
        handoff = result["reviewHandoff"]
        repo = Path(handoff["repo"])
        self.assertFalse((repo.parent / "review").exists())
        self.assertEqual(handoff["source"], result["integrationHead"])
        self.assertEqual(handoff["target"], lab.git(repo, "rev-parse", "refs/heads/main"))
        self.assertEqual(set(lab.git(repo, "diff", "--name-only", handoff["target"], handoff["source"]).splitlines()),
                         {QUERY, EMPTY})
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

    def test_resume_with_legacy_policy(self):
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
        interrupted = lab.status(root)
        self.assertEqual(interrupted["deliveryStatus"], "not_ready")
        self.assertEqual(engine.source_action(dict(interrupted, status="paused", unsettled=1)), "quarantine")
        self.assertNotIn("reviewHandoff", interrupted)
        moved = interrupted["integrationHead"]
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
            prefs.allowed_roles(dict(self.options, models={}))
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

    def invoke(self, command, *flags):
        from contextlib import redirect_stdout
        from io import StringIO
        out = StringIO()
        with patch.object(sys, "argv", ["implementation.py", command, *self.args, *map(str, flags)]), redirect_stdout(out):
            code = engine.main()
        result = json.loads(out.getvalue())
        self.assertEqual(code, int(result["status"] in ("blocked", "cancelled", "paused")), result)
        return result

    def test_preferences_and_policy(self):
        from io import StringIO
        configure_byok(self, "fixture", "other")
        runtime = dict(supportsEffort=True, efforts={"local/fixture": [], "local/other": ["high"]})
        self.options.update(maxSlots=1, maxConcurrency=2, minLaunchInterval=0.5,
                            roleOptions={"reviewer": {"local/other": ["high", "low"]}})
        self.policy.write_text(json.dumps(self.options))
        previous = dict(models=dict(self.options["models"], verifier="local/old"),
                        efforts=dict.fromkeys(self.options["models"], "default"),
                        slots=3, repairs=2, max_concurrency="unlimited", launch_interval=0)
        prefs.save(previous, self.repo)
        with patch("implementation_workers.executable"), patch("implementation_workers.probe", return_value=runtime):
            menu = self.invoke("source-check", "--preferences")
            self.assertEqual(menu["nextAction"], "confirm_settings")
            self.assertEqual(menu["previous"], previous)
            self.assertEqual(set(menu["conflicts"]), {"verifier", *prefs.FIELDS})
            self.assertEqual(menu["options"]["reviewer"]["local/other"], ["high"])
            with patch.object(sys, "stdin", StringIO("\n")) as stream:
                stream.isatty = lambda: True
                self.assertEqual(self.invoke("source", "--interactive")["status"], "cancelled")
        self.assertEqual(engine.load(prefs.path())[0], previous)
        value = menu["proposal"]
        value["models"]["reviewer"] = "local/other"
        value["efforts"]["reviewer"] = "high"
        path = self.home / "selection.json"
        path.write_text(json.dumps(value))
        self.assertEqual(self.invoke("source-check", "--settings", path)["selection"], value)
        for invalid in (dict(slots=True), dict(repairs=2), dict(max_concurrency=3),
                        dict(launch_interval=0), dict(reads=[]), dict(models=previous["models"]),
                        dict(efforts=dict(value["efforts"], reviewer="default"))):
            path.write_text(json.dumps({**value, **invalid}))
            self.assertEqual(self.invoke("source-check", "--settings", path)["status"], "blocked")
        prefs.path().write_text("broken")
        auto = self.invoke("source-check", "--unattended")
        self.assertEqual(auto["selection"]["models"], self.options["models"])
        self.assertEqual(auto["mode"], "unattended")
        self.assertEqual(prefs.path().read_text(), "broken")

    def test_terminal_edits(self):
        from io import StringIO
        configure_byok(self, "fixture")
        self.options["roleOptions"] = {"reviewer": {"local/second": ["high"]}}
        default = dict(models=self.options["models"], efforts=dict.fromkeys(self.options["models"], "default"),
                       slots=2, repairs=1, max_concurrency=6, launch_interval=0)
        menu = prefs.menu(self.options, default, dict(supportsEffort=True,
                          efforts={"local/fixture": [], "local/second": ["high"]}), engine.load)
        inputs = "2 1 1 1 1 2 1 3 1 2 2 1".replace(" ", "\n")
        with patch.object(sys, "stdin", StringIO(inputs)), patch.object(sys, "stderr", StringIO()):
            value = prefs.interactive(**menu)
        prefs.validate(value, self.options)
        self.assertEqual(value["models"]["reviewer"], "local/second")
        self.assertEqual(value["efforts"]["reviewer"], "high")
        self.assertEqual([value[k] for k in prefs.FIELDS], [3, 0, 3, 10])

    def test_saved_selection_pinned_on_resume(self):
        import implementation_workers as adapter
        set_efforts(configure_byok(self, "fixture", "other"), other=["high"])
        self.options["roleOptions"] = {"implementer": {"local/other": ["high"]}}
        self.policy.write_text(json.dumps(self.options))
        value = dict(models=dict(self.options["models"], implementer="local/other"),
                     efforts=dict(implementer="high", reviewer="default", verifier="default"),
                     slots=1, repairs=0, max_concurrency=2, launch_interval=0)
        path = self.home / "confirmed.json"
        path.write_text(json.dumps(value))
        command = [sys.executable, str(Path(__file__).with_name("fake_copilot.py").resolve())]
        with patch.object(adapter, "executable", return_value=command), patch.object(adapter.Workers, "run"):
            paused = self.invoke("source", "--settings", path, "--remember")
            self.assertEqual(paused["nextAction"], "resume", paused)
            root = Path(paused["root"])
            self.addCleanup(shutil.rmtree, root, onerror=make_writable)
            self.assertEqual(engine.load(prefs.path())[0], value)
            prefs.path().write_text("broken")
            self.assertEqual(self.invoke("source-resume", "--root", root, "--launch-interval", 5)["status"], "blocked")
        with patch.object(adapter, "executable", return_value=command), patch.object(adapter.Workers, "ask", self.ask):
            result = self.invoke("source-resume", "--root", root)
        self.verify(result)
        self.assertEqual(result["selection"], value)
        self.assertEqual(result["settings"]["selection"], value)
        self.assertEqual(prefs.path().read_text(), "broken")

    def test_preflight_command(self):
        proc = subprocess.run([sys.executable, engine.__file__, "source-check", *self.args], capture_output=True)
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], "source_preflight", result)
        self.assertEqual(result["nextAction"], "run_source")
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
                                       "--unattended", "--launch-interval", "0", "--model", "local/fixture", "--cli", os.environ["M4_TEST_SOURCE_CLI"]],
                                      capture_output=True, env=env, timeout=650)
                result = json.loads(proc.stdout)
                if result.get("root"):
                    self.addCleanup(shutil.rmtree, Path(result["root"]), onerror=make_writable)
                self.verify(result)
            finally:
                server.shutdown()
