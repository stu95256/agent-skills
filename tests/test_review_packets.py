"""Real Git snapshots, fake isolated Copilot processes, real finalizer."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from review_byok_fixture import configure_byok, set_efforts

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "workflows/review/skills/staged-review-workflow/scripts"
sys.path.insert(0, str(SCRIPTS))
import review_packets as packets
from review_dispatch import run_stage
from review_evidence import EvidenceStore, canonical_json
from review_finalize import read_record
from review_snapshot import capture_snapshot

FAKE = [sys.executable, str(ROOT / "tests/fake_copilot.py")]


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.config = configure_byok(self, "review-test", "validation-test", "chosen-a", "chosen-b", "changed")
        temp = tempfile.TemporaryDirectory(prefix="離線 review ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "master")
        self.store = EvidenceStore(self.repo, self.base / "store")
        self.plugin = ROOT / "plugins/backend"
        env = patch.dict(os.environ, REVIEW_MODEL="local/review-test", REVIEW_VALIDATOR_MODEL="local/validation-test")
        env.start()
        self.addCleanup(env.stop)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=Test", "-c",
                        "user.email=test@example.invalid", "-c", "commit.gpgSign=false",
                        *args], capture_output=True, check=True)

    def stage(self, draft, ref, *options):
        for job in read_record(self.store, ref)["jobs"]:
            role = "validator" if job["resultKind"] == "validator" else "reviewer"
            rules = Path(job["promptPath"]).read_text(encoding="utf8").rsplit("\n", 1)[0]
            self.assertIn(f"Write all {role} prose in English only", rules)
            self.assertNotIn("write concise Chinese", rules)
        result = run_stage(self.plugin, Path(ref["path"]), command=FAKE + list(options))
        packets.collect(self.store, draft, result["manifest"])
        return read_record(self.store, result["manifest"])

    def fixture(self, mode="staged", **routes):
        self.file = self.repo / "中文 file.py"
        if mode == "branch":
            self.file.write_bytes(b"before\n")
            self.git("add", ".")
            self.git("commit", "-qm", "base")
            self.git("checkout", "-qb", "topic")
        self.file.write_bytes(b"after\n")
        self.git("add", ".")
        if mode == "branch":
            self.git("commit", "-qm", "source")
        self.file.write_bytes(b"worktree fix\n")
        self.snapshot = capture_snapshot(self.store, mode)
        self.ref = packets.freeze(self.store, self.snapshot)
        routes.setdefault("scopes", [dict(skill=packets.BASELINE, paths=[self.file.name])])
        return packets.build_plan(self.store, self.plugin, self.ref, routes)

    def test_adaptive_budget_and_acp(self):
        from copilot.models import model_limits
        from review_context import budget
        data = json.loads(self.config.read_bytes())
        data["models"][0]["capabilities"]["limits"] = dict(max_prompt_tokens=45000,
                                                            max_context_window_tokens=50000)
        self.config.write_text(json.dumps(data))
        self.assertEqual(budget({}), 32000)
        self.assertEqual(budget(model_limits("local/review-test")), 31500)
        self.assertEqual(budget(dict(max_context_window_tokens=200000)), 120000)
        catalog = packets.byok_choices(FAKE + ["--fake-mode", "acp-limits"], self.store)
        limits = model_limits("local/review-test", catalog)
        self.assertEqual(limits["max_context_window_tokens"], 20000)
        self.assertEqual(limits["max_prompt_tokens_source"], "acp")
        self.assertEqual(budget(limits), 8641)
        self.assertEqual(budget(limits, 6000), 6000)

    def test_one_line_change_and_frozen_repair(self):
        path = self.repo / "large.py"
        path.write_bytes(b"# pinned caller\n" + b"value = 1\n" * 2000 + b"def fn():\n    return 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        path.write_bytes(path.read_bytes()[:-2] + b"2\n")
        self.git("add", ".")
        path.write_bytes(b"dirty caller\n")
        ref = packets.freeze(self.store, capture_snapshot(self.store, "staged"))
        routes = dict(profile="light", scopes=[dict(skill=packets.BASELINE, paths=[path.name])])
        draft, primary = packets.build_plan(self.store, self.plugin, ref, routes)
        job, = read_record(self.store, primary)["jobs"]
        prompt = Path(job["promptPath"]).read_bytes()
        self.assertLess(prompt.count(b"value = 1"), 40)
        self.assertNotIn(b"pinned caller", prompt)
        self.assertIn(b"return 1", prompt)
        self.assertIn(b"return 2", prompt)
        self.stage(draft, primary)
        repair = packets.repair_context(self.store, draft, {"scope-1": [
            dict(path=path.name, side="base", start=1, end=1)]}, "more")
        job, = read_record(self.store, repair)["jobs"]
        prompt = Path(job["promptPath"]).read_bytes()
        self.assertIn(b"pinned caller", prompt)
        packet = json.loads(prompt.splitlines()[-1])
        excerpts = {key: json.loads(value.splitlines()[0]) for key, value in packet["evidence"].items()
                    if "review-excerpt-v1" in value}
        self.assertEqual(len(excerpts), 2)
        next(iter(excerpts.values()))["end"] += 1
        with self.assertRaises(ValueError):
            packets.context_policy.verify_excerpts(self.store, read_record(self.store, ref), excerpts)
        self.assertNotIn(b"dirty caller", prompt)
        self.stage(draft, repair)
        self.assertTrue(packets.validation_plan(self.store, self.plugin, draft)["mechanically_complete"])

    def test_validator_splits_by_bytes_and_finalizes(self):
        paths = ["one.txt", "two.txt"]
        for name in paths:
            (self.repo / name).write_bytes((name.encode() + b"\n") * 900)
        self.git("add", ".")
        ref = packets.freeze(self.store, capture_snapshot(self.store, "staged"))
        draft, primary = packets.build_plan(self.store, self.plugin, ref, {
            "scopes": [dict(skill=packets.BASELINE, paths=paths)]})
        self.stage(draft, primary)
        initial = packets.validation_plan(self.store, self.plugin, draft)
        combined, = read_record(self.store, initial["stage"])["jobs"]
        draft["budgets"]["validator"]["tokens"] = combined["estimatedTokens"] - 1
        validation = packets.validation_plan(self.store, self.plugin, draft)
        jobs = read_record(self.store, validation["stage"])["jobs"]
        self.assertEqual(len(jobs), 2)
        self.assertEqual([job["requiredIds"][0] for job in jobs], initial["coverage_ids"])
        self.stage(draft, validation["stage"])
        report = packets.finish(self.store, draft)
        self.assertEqual(report["verdict"], "Approve")
        self.assertEqual(report["metrics"]["packet_splits"], 1)

    def test_split_hunk_coverage(self):
        from review_context import verify_ranges, sections
        path = self.repo / "large.txt"
        lines = [b"x" * 1600 + b"\n" for i in range(80)]
        path.write_bytes(b"".join(lines))
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        for i in (10, 30, 50, 70):
            lines[i] = b"changed-%d\n" % i
        path.write_bytes(b"".join(lines))
        self.git("add", ".")
        snap = capture_snapshot(self.store, "staged")
        ref = packets.freeze(self.store, snap)
        routes = dict(profile="light", worker_budget=13000,
                      scopes=[dict(skill=packets.BASELINE, paths=[path.name])])
        draft, primary = packets.build_plan(self.store, self.plugin, ref, routes)
        cells = draft["preflight"]["required_cells"]
        self.assertGreater(len(cells), 1)
        parts = sections(self.store, snap)
        verify_ranges(parts, cells)
        with self.assertRaises(ValueError):
            verify_ranges(parts, cells[1:])
        jobs = read_record(self.store, primary)["jobs"]
        self.assertTrue(all(job["estimatedTokens"] <= 13000 for job in jobs))
        self.assertEqual(sum(Path(j["promptPath"]).read_bytes().count(b"+changed-") for j in jobs), 4)
        with self.assertRaises(packets.Oversize):
            packets.build_plan(self.store, self.plugin, ref, dict(routes, worker_budget=50))

    def test_overflow_compacts_once(self):
        self.fixture("branch")
        selection = dict(profile="light", max_retries=1, max_concurrency=3, launch_interval=0,
                         models=dict(primary="local/chosen-a", validator="local/chosen-b"),
                         efforts=dict(primary="default", validator="default"))
        routes = dict(scopes=[dict(skill=packets.BASELINE, paths=[self.file.name])])
        result = packets.run_review(self.store, self.plugin, self.ref, routes, selection,
                                    command=FAKE + ["--fake-mode", "overflow", "--fail-once", str(self.base/"once")])
        self.assertEqual(result["state"], "inspect", result)
        draft = read_record(self.store, result["draft"])
        self.assertEqual(len(draft["stage_manifests"]), 2)
        self.assertEqual(result["outcomes"][0]["status"], "completed")
        self.assertTrue(packets.validation_plan(self.store, self.plugin, draft)["mechanically_complete"])

    def check_count(self, count):
        draft, ref = self.fixture(profile=str(count))
        jobs = read_record(self.store, ref)["jobs"]
        self.assertEqual(count, len(jobs))
        self.assertEqual(count, len({job["angle"] for job in jobs}))
        self.stage(draft, ref)
        check = packets.validation_plan(self.store, self.plugin, draft)
        self.stage(draft, check["stage"])
        self.assertEqual("Approve", packets.finish(self.store, draft)["verdict"])

    def test_user_report_language_in_both_plugins(self):
        for domain in ("backend", "frontend"):
            skills = ROOT / "plugins" / domain / "skills"
            for mode in ("branch", "staged"):
                workflow = skills / f"{mode}-review-workflow"
                dispatch = (workflow / "references/batch-dispatch.md").read_text(encoding="utf8")
                self.assertIn("Traditional Chinese (Taiwan, zh-TW)", dispatch)
                self.assertIn("../templates/final-report.md", dispatch)
            template = (skills / "staged-review-workflow/templates/final-report.md").read_text(encoding="utf8")
            self.assertIn("Traditional Chinese (Taiwan, zh-TW)", template)
            self.assertIn("in the final reply only", template)

    def test_web_guidelines_frozen_with_default_and_explicit_criteria(self):
        self.plugin = ROOT / "plugins/frontend"
        skill = "web-design-guidelines"
        root = self.plugin / "skills" / skill
        expected = b"\n\n".join(rel.encode() + b"\n" + (root / rel).read_bytes()
                                for rel in ("SKILL.md", "offline/command.md"))
        (self.repo / "page.tsx").write_bytes(b"export const Page = () => <button/>")
        self.git("add", ".")
        ref = packets.freeze(self.store, capture_snapshot(self.store, "staged"))
        for options in ({}, {"criteria": ["SKILL.md"]}, {"criteria": ["offline/command.md", "SKILL.md"]}):
            scopes = [dict(skill=packets.BASELINE, paths=["page.tsx"]),
                      dict(skill=skill, paths=["page.tsx"], **options)]
            _, primary = packets.build_plan(self.store, self.plugin, ref, {"scopes": scopes})
            job = read_record(self.store, primary)["jobs"][-1]
            packet = json.loads(Path(job["promptPath"]).read_bytes().splitlines()[-1])
            self.assertEqual(packet["criteria"].encode(), expected)
            self.assertEqual(self.store.get(job["criteriaId"]), expected)

    def test_required_criteria_missing_or_outside_skill(self):
        plugin = self.base / "plugin"
        manifest = packets.workflow(plugin) / "references/review-resources.json"
        manifest.parent.mkdir(parents=True)
        root = plugin / "skills/example"
        root.mkdir()
        (root / "SKILL.md").write_bytes(b"rules")
        (root.parent / "outside.md").write_bytes(b"other")
        for rel in ("offline/command.md", "../outside.md"):
            manifest.write_text(json.dumps({"example": {"required": [rel]}}), encoding="utf8")
            with self.assertRaisesRegex(packets.EvidenceError, "example/"):
                packets.selected_criteria(plugin, {"skill": "example"}, False)

    def test_npm_workspace_packet_and_repair(self):
        self.plugin = ROOT / "plugins/frontend"
        name = "@dnd-kit/core"
        query = dict(path="apps/web/package.json", name=name, side="new")
        manifest = self.repo / query["path"]
        manifest.parent.mkdir(parents=True)
        owner = {"dependencies": {name: "^6.0.0"}}
        manifest.write_text(json.dumps(owner))
        lock = self.repo / "package-lock.json"
        packages = {"apps/web": owner, "node_modules/" + name: {
            "version": "6.0.0", "resolved": "https://private.invalid/never-publish"}}
        lock.write_text(json.dumps(dict(lockfileVersion=2, packages=packages)))
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        packages["apps/web/node_modules/" + name] = {"version": "6.3.1"}
        lock.write_text(json.dumps(dict(lockfileVersion=3, packages=packages)))
        (self.repo / "page.ts").write_bytes(b"export const page = 1")
        self.git("add", ".")
        ref = packets.freeze(self.store, capture_snapshot(self.store, "staged"))
        lock.write_text("dirty")
        manifest.write_text("dirty")
        scope = dict(skill=packets.BASELINE, paths=["page.ts"], packages=[query])
        draft, primary = packets.build_plan(self.store, self.plugin, ref, dict(profile="light", scopes=[scope]))

        def versions(stage):
            job, = read_record(self.store, stage)["jobs"]
            packet = json.loads(Path(job["promptPath"]).read_bytes().splitlines()[-1])
            return {data["side"]: data["version"] for key, value in packet["evidence"].items()
                    if "review-npm-v1" in value and key in packet["cells"][0]["evidence_ids"]
                    for data in [json.loads(value)]}

        self.assertEqual(versions(primary), {"new": "6.3.1"})
        base = dict(query, side="base", kind="package_version")
        self.stage(draft, primary)
        repair = packets.repair_context(self.store, draft, {"scope-1": [base]}, "npm")
        self.assertEqual(versions(repair), {"base": "6.0.0", "new": "6.3.1"})
        self.stage(draft, repair)
        self.assertTrue(packets.validation_plan(self.store, self.plugin, draft)["mechanically_complete"])
        for path in (self.store.root / "objects").glob("*"):
            self.assertNotIn(b"never-publish", path.read_bytes())
        forged = dict(json.loads(packets.package_bytes(self.store, read_record(self.store, ref), query, {})),
                      version="9.9.9")
        draft["evidence"].append(packets.freeze(self.store, forged))
        with self.assertRaisesRegex(ValueError, "npm evidence differs"):
            packets.prepare(self.store, draft)

    def test_npm_branch_cli_and_unknown(self):
        owner = {"dependencies": {"lib": "^1"}}
        (self.repo / "package.json").write_text(json.dumps(owner))
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "topic")
        lock = self.repo / "package-lock.json"
        lock.write_text(json.dumps({"lockfileVersion": 3, "packages": {
            "": owner, "node_modules/lib": {"version": "1.2.3"}}}))
        (self.repo / "app.js").write_text("import 'lib'")
        self.git("add", ".")
        self.git("commit", "-qm", "source")
        snapshot = capture_snapshot(self.store, "branch")
        ref = packets.freeze(self.store, snapshot)
        self.git("checkout", "-q", "master")
        output = subprocess.check_output([sys.executable, str(SCRIPTS / "review_snapshot.py"), "package",
            "--repo", str(self.repo), "--store", str(self.store.root), "--snapshot", ref["id"],
            "--side", "new", "--name", "lib", "--path", "package.json"])
        data = json.loads(output)
        self.assertEqual(data["metadata"]["version"], "1.2.3")
        self.assertEqual(json.loads(self.store.verify_descriptor(data["evidence"])), data["metadata"])
        query = dict(side="base", name="lib", path="package.json")
        self.assertEqual(json.loads(packets.package_bytes(self.store, snapshot, query, {}))["status"], "unknown")
        for bad in (dict(name="../lib"), dict(path="package-lock.json"), dict(side="working")):
            with self.assertRaises(ValueError):
                packets.package_bytes(self.store, snapshot, dict(query, **bad), {})

    def test_snapshot_exploration_to_validator(self):
        self.plugin = ROOT / "plugins/frontend"
        owner = {"dependencies": {"lib": "^1"}}
        (self.repo / "package.json").write_text(json.dumps(owner))
        (self.repo / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
            "": owner, "node_modules/lib": {"version": "1.2.3"}}}))
        (self.repo / "store.ts").write_text("export function resetOrder() { from = null }")
        for path in (".env.local", ".npmrc", "secret.key", "node_modules/a/index.js"):
            target = self.repo / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_text("resetOrder restricted")
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "base")
        (self.repo / "page.ts").write_text("resetOrder()")
        self.git("add", ".")
        (self.repo / "store.ts").write_text("dirty")
        snapshot = capture_snapshot(self.store, "staged")
        ref = packets.freeze(self.store, snapshot)
        scope = dict(skill=packets.BASELINE, paths=["page.ts"], risk="high")
        draft, primary = packets.build_plan(self.store, self.plugin, ref, dict(scopes=[scope]))
        for job in read_record(self.store, primary)["jobs"]:
            self.assertNotIn(b"from = null", Path(job["promptPath"]).read_bytes())
        manifest = self.stage(draft, primary, "--fake-mode", "explore")
        self.assertEqual(manifest["counts"]["returned"], 2)
        ready = packets.prepare(self.store, draft)
        self.assertEqual(set(ready["discoveries"]), {"scope-1-a", "scope-1-b"})
        keys = ready["discoveries"]["scope-1-a"]
        self.assertEqual(keys, ready["discoveries"]["scope-1-b"])
        results = {row["tool"]: row["result"] for row in (json.loads(self.store.get(k)) for k in keys)}
        self.assertEqual(results["list"]["paths"], ["package.json", "page.ts", "store.ts"])
        self.assertEqual([m["path"] for m in results["search"]["matches"]], ["page.ts", "store.ts"])
        self.assertIn("from = null", results["read"]["text"])
        self.assertEqual(results["package"]["version"], "1.2.3")
        validation = packets.validation_plan(self.store, self.plugin, draft)
        job, = read_record(self.store, validation["stage"])["jobs"]
        packet = json.loads(Path(job["promptPath"]).read_bytes().splitlines()[-1])
        self.assertEqual(packet["discovered_by_seat"], ready["discoveries"])
        self.assertTrue(set(keys) <= set(packet["evidence_ids"]))
        self.stage(draft, validation["stage"], "--fake-mode", "explore")
        self.assertEqual("Approve", packets.finish(self.store, draft)["verdict"])
        forged = copy.deepcopy(draft)
        extra = packets.freeze(self.store, dict(json.loads(self.store.get(keys[0])), result={"text": "fake"}))
        forged["evidence"].append(extra)
        forged["preflight"]["evidence_ids"].append(extra["id"])
        with self.assertRaisesRegex(ValueError, "worker ledger"):
            packets.prepare(self.store, forged)
        draft["evidence"] = [r for r in draft["evidence"] if r["id"] != keys[0]]
        draft["preflight"]["evidence_ids"].remove(keys[0])
        with self.assertRaisesRegex(ValueError, "discovered evidence"):
            packets.prepare(self.store, draft)

    def test_explorer_scope_and_budgets(self):
        from review_explore import Explorer, Session
        (self.repo / "x.ts").write_text("before")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "topic")
        (self.repo / "x.ts").write_text("after")
        (self.repo / "large.txt").write_bytes(b"a" * 2_000_001)
        (self.repo / "binary.dat").write_bytes(b"after\0")
        self.git("add", ".")
        self.git("commit", "-qm", "topic")
        snapshot = capture_snapshot(self.store, "branch")
        self.git("checkout", "-q", "master")
        explorer = Explorer(self.store, snapshot)
        result = explorer.execute("search", dict(side="new", query="after"))
        self.assertEqual(result["skipped"], 2)
        self.assertEqual(result["matches"], [dict(path="x.ts", lines=[1], total=1)])
        args = dict(path="x.ts", side="new", start=1, end=1)
        for side, expected in (("base", "before"), ("new", "after")):
            self.assertEqual(explorer.execute("read", dict(args, side=side))["text"], expected)
        for path in ("../x.ts", "x.ts/../x.ts", ".git/config", ".env", "package-lock.json"):
            with self.assertRaises(ValueError):
                explorer.execute("read", dict(args, path=path))
        session = Session(explorer, dict(tokens=1000, searches=1, reads=1))
        session.call("read", args)
        with self.assertRaisesRegex(ValueError, "limit"):
            session.call("read", args)
        with self.assertRaisesRegex(ValueError, "budget"):
            Session(explorer, dict(tokens=1, searches=1, reads=1)).call("list", dict(side="new"))

    def test_frozen_focus_without_extra_seats(self):
        self.plugin = ROOT / "plugins/frontend"
        for path, text in {"api.ts": "export const load = () => fetch('/orders')",
                           "middle.ts": "export {load} from './api.js'",
                           "page.ts": "import {load} from './middle'",
                           "page.test.ts": "test('loads', () => expect(actual).toEqual(expected))",
                           "unrelated.ts": "let a = 1"}.items():
            (self.repo / path).write_text(text)
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        (self.repo / "api.ts").write_text("export const load = () => fetch('/orders').catch(() => [])")
        (self.repo / "page.test.ts").write_text("test.skip('loads', () => {})")
        (self.repo / "unrelated.ts").write_text("let a = 2")
        self.git("add", ".")
        (self.repo / "page.ts").write_text("no imports in dirty file")
        (self.repo / "unrelated.ts").write_text("catch (error) {}")
        ref = packets.freeze(self.store, capture_snapshot(self.store, "staged"))
        scopes = [dict(skill=packets.BASELINE, paths=["page.test.ts", "api.ts"], context=["page.ts", "middle.ts"]),
                  dict(skill=packets.BASELINE, paths=["unrelated.ts"])]
        _, primary = packets.build_plan(self.store, self.plugin, ref, {"scopes": scopes})
        jobs = read_record(self.store, primary)["jobs"]
        self.assertEqual(len(jobs), 4)
        data = [json.loads(Path(j["promptPath"]).read_bytes().splitlines()[-1]) for j in jobs]
        cues = data[0]["reviewFocus"]
        self.assertEqual(cues["testQuality"]["paths"], ["page.test.ts"])
        self.assertEqual(cues["silentFailure"]["paths"], ["api.ts"])
        self.assertEqual(cues["impact"]["pinnedImports"]["new"]["edges"],
                         [["api.ts", "middle.ts"], ["middle.ts", "page.ts"]])
        self.assertNotIn("reviewFocus", data[2])

    def test_automated_review_pins_settings_and_finishes(self):
        self.fixture()
        selection = dict(profile="4", max_retries=0, max_concurrency=0, launch_interval=0,
                         models=dict(primary="local/chosen-a", validator="local/chosen-b"),
                         efforts=dict(primary="default", validator="default"))
        routes = dict(scopes=[dict(skill=packets.BASELINE, paths=[self.file.name])])
        result = packets.run_review(self.store, self.plugin, self.ref, routes, selection, command=FAKE)
        self.assertEqual("Approve", result["verdict"], result)
        draft = read_record(self.store, result["draft"])
        self.assertEqual("4", draft["preflight"]["profile"])
        stages = [read_record(self.store, ref) for ref in draft["stage_manifests"]]
        self.assertEqual(["primary", "validation"], [x["kind"] for x in stages])
        for stage in stages:
            self.assertEqual(0, stage["execution"]["maxRetries"])
            self.assertEqual("unlimited", stage["execution"]["maxConcurrency"])
            self.assertEqual(0, stage["execution"]["launchInterval"])

        duplicate = packets.run_review(self.store, self.plugin, self.ref, routes, selection, command=FAKE)
        self.assertEqual("blocked", duplicate["state"])
        self.assertIn("already reserved", duplicate["error"])

    def test_invalid_validator_flags_retried_by_dispatch(self):
        from copilot.scheduler import LaunchGate
        self.fixture()
        invoke = LaunchGate.invoke

        def invalid_once(gate, job, attempt, *args):
            invoke(gate, job, attempt, *args)
            if job["resultKind"] == "validator" and attempt["number"] == 1:
                record = json.loads(attempt["raw"])
                attempt["raw"] = json.dumps(dict(record, valid="true"))

        routes = dict(scopes=[dict(skill=packets.BASELINE, paths=[self.file.name])])
        with patch.object(LaunchGate, "invoke", invalid_once), patch("copilot.scheduler.RETRY_DELAY", 0):
            result = packets.run_review(self.store, self.plugin, self.ref, routes, None, command=FAKE)
        self.assertEqual("Approve", result["verdict"], result)
        draft = read_record(self.store, result["draft"])
        validation = read_record(self.store, draft["stage_manifests"][-1])
        self.assertEqual("validation", validation["kind"])
        for row in validation["jobs"]:
            bad, retry = read_record(self.store, row["result"])["attempts"]
            self.assertEqual("invalid validator flags", bad["error"])
            self.assertIn("correctionPrompt", retry)

    def test_inspection_pause_and_resume_without_extra_workers(self):
        self.fixture()
        routes = dict(profile="light", scopes=[dict(skill=packets.BASELINE, paths=[self.file.name], risk="routine")])
        result = packets.run_review(self.store, self.plugin, self.ref, routes, None, command=FAKE)
        self.assertEqual("inspect", result["state"])
        draft = read_record(self.store, result["draft"])
        with patch.object(packets, "run_stage", side_effect=AssertionError):
            result = packets.complete_review(self.store, self.plugin, draft, command=FAKE)
        self.assertEqual("Approve", result["verdict"], result)

    def test_four_reviews(self):
        self.check_count(4)

    def test_eight_reviews(self):
        self.check_count(8)

    def test_models_pinned_across_stages_without_shell_settings(self):
        set_efforts(self.config, **{"chosen-a": ["low"], "chosen-b": ["high"]})
        models = {"primary": "local/chosen-a", "validator": "local/chosen-b"}
        with patch.dict(os.environ, REVIEW_MODEL="", REVIEW_VALIDATOR_MODEL=""):
            draft, ref = self.fixture(models=models, efforts={"primary": "low", "validator": "high"})
            self.assertEqual({"low"}, {job["effort"] for job in read_record(self.store, ref)["jobs"]})
            self.assertEqual({"local/chosen-a"}, {job["model"] for job in read_record(self.store, ref)["jobs"]})
            self.stage(draft, ref)
            check = packets.validation_plan(self.store, self.plugin, draft)
            self.assertEqual({"high"}, {job["effort"] for job in read_record(self.store, check["stage"])["jobs"]})
            self.assertEqual({"local/chosen-b"}, {job["model"] for job in read_record(self.store, check["stage"])["jobs"]})
            self.stage(draft, check["stage"])
            self.assertEqual("Approve", packets.finish(self.store, draft)["verdict"])

    def test_staged_deep_quorum_usage_and_recheck(self):
        draft, ref = self.fixture(scopes=[dict(skill=packets.BASELINE, paths=["中文 file.py"], security=True)])
        a, b = read_record(self.store, ref)["jobs"]
        self.assertNotEqual(a["angle"], b["angle"])
        self.assertEqual("Backend Security Reviewer", b["agentName"])
        self.assertNotIn("worktree fix", Path(a["promptPath"]).read_text(encoding="utf8"))
        self.assertNotIn(b["expected"]["reviewer_id"], Path(a["promptPath"]).read_text(encoding="utf8"))
        self.stage(draft, ref)
        check = packets.validation_plan(self.store, self.plugin, draft)
        self.assertTrue(check["mechanically_complete"])
        self.assertEqual("Incomplete", packets.finish(self.store, draft)["verdict"])
        self.stage(draft, check["stage"])
        result = packets.finish(self.store, draft)
        self.assertEqual("Approve", result["verdict"])
        usage = result["metrics"]["worker_usage"]
        self.assertEqual([90, 30, 15, None], [usage[key] for key in
                         ("input_tokens", "output_tokens", "cached_tokens", "ai_credits")])
        self.git("add", ".")
        self.assertEqual("Incomplete", packets.finish(self.store, draft)["verdict"])

    def test_branch_light_merged_claim_and_disputed_drop(self):
        draft, ref = self.fixture("branch", profile="輕量",
                                  scopes=[dict(skill=packets.BASELINE, paths=["中文 file.py"], risk="routine")])
        plan = read_record(self.store, ref)
        job, = plan["jobs"]
        text = Path(job["promptPath"]).read_text(encoding="utf-8")
        self.assertIn("merge-base-to-source", text)
        self.assertNotIn("worktree fix", text)
        self.assertIn("before", text)
        cell, = draft["preflight"]["required_cells"]
        finding = dict(path=self.file.name, line=1, line_side="new", severity="high", finding_kind="defect",
                       is_blocking=True, confidence="high", evidence_refs=cell["evidence_ids"],
                       summary="Synthetic defect", trigger="input", expected_behavior="contract", regression_evidence="delta",
                       counterevidence_checked="guard", why_it_matters="breaks caller", recommended_fix="repair")
        record = dict(**job["expected"], status="completed", skill_criteria_injected=True,
                      reviewed_scope=[cell["cell_id"]], unreviewed_scope=[], evidence=[], missing_evidence=[],
                      inspections={cell["cell_id"]: "synthetic trace"},
                      findings=[dict(**finding, finding_id=f"f{n}") for n in range(2)])
        rules, data = text.strip().rsplit("\n", 1)
        response = self.store.publish((rules + "\n").encode() + canonical_json({**json.loads(data), "record": record}))
        job.update(promptPath=response["path"], promptSha256=response["sha256"])
        self.stage(draft, packets.freeze(self.store, plan))
        duplicate = draft["candidates"].pop()
        candidate, = draft["candidates"]
        candidate["originals"].extend(duplicate["originals"])
        candidate.update(disposition="drop", reason="disputed")
        validation = packets.validation_plan(self.store, self.plugin, draft)
        self.assertEqual([], validation["coverage_ids"])
        self.assertEqual(["c1"], validation["claim_ids"])
        self.stage(draft, validation["stage"])
        result = packets.finish(self.store, draft)
        self.assertEqual("Incomplete", result["verdict"])
        self.assertEqual(1, result["metrics"]["duplicates"])
        self.assertEqual(1, result["metrics"]["confirmed"])
        self.assertIn("Synthetic defect", self.store.verify_descriptor(result["report"]).decode())

    def test_frontend_scope_filters_patch_and_unknown_totals(self):
        self.plugin = ROOT / "plugins/frontend"
        (self.repo / "unrelated").write_bytes(b"unrelated source\n")
        self.git("add", ".")
        draft, ref = self.fixture(profile="light", scopes=[
            dict(skill=packets.BASELINE, paths=["中文 file.py", "unrelated"], risk="routine"),
            dict(skill="query-cache-review", paths=["中文 file.py"], risk="routine")])
        job = read_record(self.store, ref)["jobs"][1]
        prompt = Path(job["promptPath"]).read_text(encoding="utf8")
        self.assertNotIn("unrelated source", prompt)
        self.assertNotIn("skill-routing.md", prompt)
        self.stage(draft, ref, "--fake-mode", "missing-usage")
        self.assertIsNone(packets.validation_plan(self.store, self.plugin, draft)["stage"])
        result = packets.finish(self.store, draft)
        self.assertEqual("Approve", result["verdict"])
        self.assertIsNone(result["metrics"]["worker_usage"]["input_tokens"])
        for profile in ("quick", "standard"):
            with self.assertRaises(ValueError):
                packets.build_plan(self.store, self.plugin, self.ref, dict(profile=profile))

    def test_stale_draft_or_reverse_manifest_order_cannot_hide_a_repair(self):
        draft, ref = self.fixture(profile="light", scopes=[
            dict(skill=packets.BASELINE, paths=["中文 file.py"], risk="routine")])
        self.stage(draft, ref)
        stale = copy.deepcopy(draft)
        self.assertEqual("Approve", packets.finish(self.store, stale)["verdict"])
        lock = self.store.root / "dispatch" / draft["runId"] / "active"
        lock.mkdir()
        with self.assertRaisesRegex(ValueError, "active"):
            packets.finish(self.store, stale)
        lock.rmdir()
        plan = read_record(self.store, ref)
        plan.update(kind="repair", stageId="fix", model="local/changed")
        self.stage(draft, packets.freeze(self.store, plan), "--fake-mode", "malformed")
        with self.assertRaisesRegex(ValueError, "omits"):
            packets.finish(self.store, stale)
        self.assertEqual("Incomplete", packets.finish(self.store, draft)["verdict"])
        draft["stage_manifests"].reverse()
        with self.assertRaisesRegex(ValueError, "order"):
            packets.finish(self.store, draft)

    def test_smoke_ignores_external_git_environment(self):
        index = self.base / "external-index"
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(index), "GIT_WORK_TREE": str(self.repo),
                                     "GIT_DIR": str(self.repo / ".git")}):
            result = packets.smoke(self.plugin, command=FAKE)
        self.assertEqual("Approve", result["verdict"])
        self.assertFalse(index.exists())

    def test_another_worktree_empty_index_cannot_substitute(self):
        self.fixture("branch")
        other = self.base / "other"
        self.git("worktree", "add", "-q", "--detach", str(other))
        self.git("add", ".")
        result = subprocess.run([sys.executable, str(SCRIPTS / "review_snapshot.py"), "staged",
                                 "--repo", str(other), "--store", str(self.store.root),
                                 "--expected-checkout", str(self.repo)], capture_output=True)
        self.assertNotEqual(0, result.returncode)
        self.assertEqual("Incomplete", json.loads(result.stdout)["verdict"])
        self.assertIn("checkout", json.loads(result.stdout)["error"])

