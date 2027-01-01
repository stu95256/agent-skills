"""Source adapter exercises a real, disposable target repository."""
import json
from contextlib import nullcontext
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
import implementation_tdd as tdd
from implementation_source import Source, Repair
from test_implementation_workers import make_writable, LocalModel

QUERY, EMPTY, CLIENT = "src/orders/query.ts", "src/orders/empty.js", "src/orders/client.ts"
CODE = {QUERY: "import {get} from './client'\nexport const list = () => get('/orders')\n",
        EMPTY: "export const empty = 'No orders'\n"}


MODULE, TEST = "src/orders/page.mjs", "src/orders/page.test.mjs"
BUG = "export const page = () => 2;\n"
FIX = BUG.replace("2", "1")
REGRESSION = """import test from 'node:test';
import assert from 'node:assert/strict';
import {page} from './page.mjs';
test('AC1', () => assert.equal(page(), 1));
"""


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
        self.assertEqual(result["behaviorUnverified"], ["AC1"])
        self.assertEqual(result["acceptanceChecks"]["AC1"]["level"], "static")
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

    def regression_project(self):
        plan = json.loads(self.plan.read_bytes())
        (self.repo / MODULE).write_bytes(BUG.encode())
        lab.git(self.repo, "add", MODULE)
        lab.git(self.repo, "commit", "-m", "Wrong page")
        plan.update(baseSha=engine.head(self.repo), scope=[MODULE, TEST], finalChecks=["AC1"])
        plan["tasks"][0].update(writes=plan["scope"], checks=["AC1"])
        self.plan.write_text(json.dumps(plan))
        rule = dict(kind="tdd", image=os.getenv("M4_DOCKER_IMAGE", "node@sha256:" + "a" * 64),
                    test=TEST, production=[MODULE], expected=1, counterexample=2)
        self.options.update(planHash=engine.load(self.plan)[1], scope=plan["scope"], checks=["AC1"],
                            reads=[CLIENT, MODULE, TEST], runners={"AC1": rule})
        self.policy.write_text(json.dumps(self.options))
        return self.regression_resume()

    def regression_resume(self):
        with patch.object(Source, "image_preflight") if not os.getenv("M4_DOCKER_IMAGE") else nullcontext():
            project = self.project()
        project.cancel = threading.Event()
        project.workers = self
        return project

    def test_scoped_probe(self):
        import implementation_strategy as strategy
        self.assertTrue(next(iter(self.project().strategies.values()))["staticOnly"])
        plan = json.loads(self.plan.read_bytes())
        plan.update(scope=[MODULE], finalChecks=["AC1"])
        plan["tasks"][0].update(goal="normalize API response", writes=[MODULE], checks=["AC1"])
        self.plan.write_text(json.dumps(plan))
        rule = dict(kind="property", image="node@sha256:" + "a"*64, entry=MODULE, files=[MODULE],
                    domain="integer", transform="normalize", seed=17, runs=50)
        self.options.update(planHash=engine.load(self.plan)[1], scope=[MODULE], checks=["AC1"],
                            reads=[CLIENT, MODULE], runners={"AC1": rule})
        self.policy.write_text(json.dumps(self.options))
        with patch.object(Source, "image_preflight"):
            project = self.project()
        key = plan["tasks"][0]["id"]
        self.assertIn("property", project.strategies[key]["recommended"])
        self.assertFalse(project.strategies[key]["staticOnly"])
        project.container = ["docker"]
        (self.repo / MODULE).write_text("export const normalize = Math.abs")
        result = dict(kind="property", passed=True, seed=17, runs=50, replay="")
        with patch("subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps(result).encode()
            self.assertEqual(project.package(self.repo, rule), result)
            self.assertIn("--network=none", run.call_args.args[0])
            self.assertEqual(json.loads(run.call_args.kwargs["input"]), rule)
        evidence = dict(id="AC1", observation=result, exitCode=0, **project.probes["AC1"])
        status = dict(probes=project.probes, integrationHead="f",
                      queue=[dict(task=key, phase="integrated", head="t", candidate="c")],
                      projectChecks=[dict(stage=s, sha=s[0], taskId=key, exitCode=0, results=[evidence])
                                     for s in ("task", "candidate", "final")])
        self.assertEqual(strategy.verify_probes(status), ["AC1"])
        result["runs"] = 0
        with self.assertRaisesRegex(ValueError, "task"):
            strategy.verify_probes(status)
        result["runs"] = 50
        status["projectChecks"].pop(1)
        with self.assertRaisesRegex(ValueError, "candidate"):
            strategy.verify_probes(status)
        with self.assertRaises(ValueError):
            strategy.report(rule, json.dumps(dict(result, seed=19)).encode())
        for edits in [dict(files=[MODULE, ".env"]), dict(runs=1), dict(seed=True)]:
            project.rules["AC1"] = dict(rule, **edits)
            with self.assertRaises(ValueError):
                strategy.configure(project)
        browser = dict(kind="browser", image=rule["image"], entry="page.html", files=["page.html"],
                       viewport=dict(width=320, height=480), steps=[dict(action="click", selector="button")])
        with self.assertRaisesRegex(ValueError, "assertion"):
            strategy.validate(browser)
        with self.assertRaisesRegex(ValueError, "digest"):
            strategy.validate(dict(browser, kind="visual"))

    def test_tdd_reporter(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / MODULE).parent.mkdir(parents=True)
            (directory / MODULE).write_text(BUG)
            for text, result in [
                (REGRESSION, "red"), (REGRESSION.replace("AC1", "AC2"), None),
                (REGRESSION.replace("test(", "test.skip("), None),
                (REGRESSION.replace("page(), 1", "page(), 3"), None),
                (REGRESSION.replace("page(), 1", "4, 1"), None),
                (REGRESSION.replace("page()", "missing()"), None),
                (REGRESSION + "broken(", None), ("// no tests", None),
            ]:
                with self.subTest(text=text):
                    (directory / TEST).write_text(text)
                    self.assertEqual(self.local_case(directory), result)

    def local_case(self, directory):
        # Only the literal synthetic fixtures above run locally. Production requires Docker.
        with tempfile.TemporaryDirectory() as tmp:
            cmd = tdd.runner_args(Path(tmp), dict(case="AC1", test=TEST))
            cmd[1] = str(Path(tmp) / cmd[1])
            result = subprocess.run(cmd, cwd=directory, input=b'{"expected":1,"counterexample":2}',
                                    capture_output=True, timeout=15)
        return result.stdout.decode() if result.returncode == 0 else None

    def test_tdd_repair_and_resume(self):
        project = self.regression_project()
        root = lab.create(None, None, 1, project=project)
        self.addCleanup(shutil.rmtree, root, onerror=make_writable)
        cancel = project.cancel
        phases = []

        def answer(role, context, content, *, project):
            if role != "implementer":
                return "PASS", "{}"
            phase = context["phase"]
            phases.append(phase)
            if phase == "red":
                self.assertEqual(project["task"]["writes"], [TEST])
                return {TEST: REGRESSION}, "{}"
            self.assertEqual(project["inputs"][TEST], REGRESSION)
            self.assertEqual(project["task"]["writes"], [MODULE])
            if phases.count("green") == 1:
                cancel.set()
                return {MODULE: FIX}, "{}"
            if phases.count("green") == 2:
                return {MODULE: BUG + "// still wrong\n"}, "{}"
            return {MODULE: FIX}, "{}"

        def run_fixture(directory, rule, case):
            self.assertEqual((directory / TEST).read_text(), REGRESSION)
            self.assertIn((directory / MODULE).read_text(), (BUG, BUG + "// still wrong\n", FIX))
            return self.local_case(directory)

        def drive(project):
            runner = nullcontext() if os.getenv("M4_DOCKER_IMAGE") else patch.object(project, "package", run_fixture)
            with runner, patch.object(self, "ask", answer):
                lab.drive(root, project.digest, project.report, workers=project, project=project)

        drive(project)
        self.assertEqual(lab.status(root)["status"], "paused")
        self.assertEqual(lab.status(root)["behaviorVerified"], [])
        project = self.regression_resume()
        drive(project)
        state = lab.status(root)
        self.assertEqual(state["status"], "completed", state["queue"])
        self.assertEqual(phases, ["red", "green", "green", "green"])
        self.assertEqual(state["behaviorVerified"], ["AC1"])
        self.assertEqual(state["behaviorUnverified"], [])
        self.assertEqual(len(state["redEvidence"]), 3)
        for stage in ("task", "candidate", "final"):
            incomplete = [e for e in state["projectChecks"] if e["stage"] != stage]
            with self.assertRaisesRegex(ValueError, "missing TDD"):
                tdd.verify_evidence(dict(state, projectChecks=incomplete))
        hashes = {e["testSha256"] for e in state["redEvidence"]}
        self.assertEqual(hashes, {tdd.sha(REGRESSION)})
        for event in state["projectChecks"][-3:]:
            self.assertEqual(event["results"][0]["phase"], "green")
            self.assertIn(event["results"][0]["testSha256"], hashes)
        lab.git(self.repo, "apply", "--check", state["patch"])
        self.assertFalse((self.repo / TEST).exists())
        self.assertEqual((self.repo / MODULE).read_text(), BUG)

    def test_tdd_docker_contract(self):
        project = self.regression_project()
        rule = project.rules["AC1"]
        case = project.cases["T1"]
        (self.repo / TEST).write_text(REGRESSION)
        project.container = ["docker"]
        def dispatch(argv, **kwargs):
            self.assertIn("--network=none", argv)
            self.assertIn("--read-only", argv)
            self.assertIn("-i", argv)
            self.assertEqual(argv[-5:], ["node", rule["image"], ".tdd.cjs", TEST, "AC1"])
            self.assertEqual(json.loads(kwargs["input"]), {"expected": 1, "counterexample": 2})
            projected = Path(argv[argv.index("--mount") + 1].split("src=")[1].split(",")[0])
            self.assertEqual((projected / ".tdd.cjs").read_text(), tdd.REPORTER)
            self.assertFalse((projected / ".git").exists())
            self.assertFalse((projected / ".env").exists())
            return subprocess.CompletedProcess(argv, 0, b"red")
        with patch("subprocess.run", side_effect=dispatch):
            self.assertEqual(project.package(self.repo, rule, case), "red")
        for code, text in [(1, b"red"), (0, b""), (0, b"unexpected")]:
            with patch("subprocess.run", return_value=subprocess.CompletedProcess([], code, text)):
                with self.assertRaisesRegex(ValueError, "runner failure"):
                    project.package(self.repo, rule, case)

    def test_tdd_rejects_bypass(self):
        project = self.regression_project()
        project.root = self.home
        project.prepare("T1", self.repo)
        context = dict(baseSha="a", worktreeId="test")
        with self.assertRaisesRegex(ValueError, "scope"):
            project.red("T1", self.repo, {MODULE: FIX}, context)
        with patch.object(project, "package", return_value="green"), self.assertRaisesRegex(ValueError, "already"):
            project.red("T1", self.repo, {TEST: REGRESSION}, context)
        (self.repo / TEST).unlink()
        with patch.object(project, "package", return_value="red"):
            project.red("T1", self.repo, {TEST: REGRESSION}, context)
        with self.assertRaisesRegex(ValueError, "scope"):
            project.normalize("T1", {MODULE: FIX, TEST: "// skip"}, project.production("T1"))
        for name in (TEST, CLIENT):
            original = (self.repo / name).read_bytes()
            (self.repo / name).write_text("// bypass")
            with self.assertRaisesRegex(ValueError, "test or fixture changed"):
                project.test(self.repo, ["AC1"])
            (self.repo / name).write_bytes(original)
        (self.repo / TEST).unlink()
        self.options["runners"]["AC1"]["production"] = [MODULE, TEST]
        self.policy.write_text(json.dumps(self.options))
        with self.assertRaisesRegex(ValueError, "exclusive"):
            self.regression_resume()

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
                          efforts={"local/fixture": [], "local/second": ["high"]}))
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
