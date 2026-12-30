"""Offline stage-v1 contract tests. No installed Copilot or user account is used."""
from __future__ import annotations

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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workflows/review/skills/staged-review-workflow/scripts"))
import review_dispatch as dispatch
from review_evidence import EvidenceStore, canonical_json
from review_finalize import content_id, read_record, stage_results
from review_snapshot import capture_snapshot

FAKE = [sys.executable, str(ROOT / "tests/fake_copilot.py")]
PLUGIN = ROOT / "plugins/backend"


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.config = configure_byok(self, "test-one", "test-two", "test-three", "probe")
        temp = tempfile.TemporaryDirectory(prefix="中文 Review ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        repo = self.base / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        self.store = EvidenceStore(repo, self.base / "store")
        self.store.root.mkdir(mode=0o700)
        (repo / "file").write_bytes(b"test")
        subprocess.run(["git", "-C", str(repo), "add", "file"], check=True)
        snapshot = capture_snapshot(self.store, "staged")
        self.snapshot = snapshot["snapshot_id"]
        self.ref = self.store.publish(canonical_json(snapshot))
        self.plan = dict(schema="review-stage-v1", repoPath=str(repo), storePath=str(self.store.root),
                         runId="run", stageId="first", snapshotId=self.snapshot, snapshot=self.ref, kind="primary", model="local/test-one",
                         jobs=[self.job("one"), self.job("two")])

    def job(self, name):
        skill = PLUGIN / "skills/code-review-and-quality/SKILL.md"
        criteria = self.store.publish(skill.read_bytes())
        expected = dict(snapshot_id=self.snapshot, scope_id="scope", packet_id=name, reviewer_id=name,
                        skill_used="code-review-and-quality", skill_path=str(skill))
        cells = [dict(cell_id="cell", path="file", skill_used=expected["skill_used"])]
        prompt = self.store.publish(canonical_json(dict(expected=expected, cells=cells, angle=name,
            criteria_id=criteria["id"], criteria=skill.read_bytes().decode())))
        return dict(id=name, description=name, agentName="Backend Reviewer", resultKind="primary",
                    angle=name, assignedCells=["cell"], cellInventory=content_id(cells),
                    expected=expected, criteriaId=criteria["id"], promptPath=prompt["path"],
                    promptSha256=prompt["sha256"])

    def submit(self, **options):
        plan_path = Path(self.store.publish(canonical_json(self.plan))["path"])
        return dispatch.run_stage(PLUGIN, plan_path, command=FAKE, **options)

    def results(self, response):
        manifest = read_record(self.store, response["manifest"])
        self.assertEqual("review-stage-result-v1", manifest["schema"])
        stage_results(self.store, [response["manifest"]], self.snapshot)
        return [read_record(self.store, row["result"]) for row in manifest["jobs"]]

    def test_partial_failure_preserves_utf8_and_successful_sibling(self):
        job = self.plan["jobs"][1]
        packet = json.loads(Path(job["promptPath"]).read_bytes())
        bad = self.store.publish(canonical_json({**packet, "record": {"snapshot_id": "錯誤"}}))
        job.update(promptPath=bad["path"], promptSha256=bad["sha256"])
        out = self.submit()
        self.assertNotIn("jobs", out)
        a, b = self.results(out)
        self.assertEqual(["returned", "failed"], [a["status"], b["status"]])
        self.assertEqual(1, len(b["attempts"]))
        self.assertIn("錯誤", self.store.verify_descriptor(b["attempts"][0]["raw"]).decode())
        self.plan.update(stageId="fix", kind="repair", jobs=[self.job("one"), self.job("two")])
        a, b = self.results(self.submit())
        self.assertEqual([1, 2], [len(x["attempts"]) for x in (a, b)])
        self.assertEqual("returned", b["status"])

    def test_duplicate_reservation_snapshot_and_unsettled_run(self):
        self.submit()
        with self.assertRaises((OSError, ValueError)):
            self.submit()
        self.plan.update(stageId="new", snapshotId="other")
        for job in self.plan["jobs"]:
            job["expected"]["snapshot_id"] = "other"
        with self.assertRaises(ValueError):
            self.submit()
        (self.store.root / "dispatch/run/active").mkdir()
        self.plan["snapshotId"] = self.snapshot
        for job in self.plan["jobs"]:
            job["expected"]["snapshot_id"] = self.snapshot
        with self.assertRaises((OSError, ValueError)):
            self.submit()

    def test_effort_validation_repair_and_reuse(self):
        set_efforts(self.config, **{"test-one": ["low", "high"]})
        with self.assertRaisesRegex(ValueError, "effort"):
            self.submit(effort="max")
        self.submit(effort="low")
        self.plan.update(kind="repair", stageId="same")
        del self.plan["model"]
        for row in self.results(self.submit()):
            self.assertTrue(row["reused"])
            self.assertEqual("low", row["attempts"][-1]["effort"])
        self.plan.update(stageId="different")
        for row in self.results(self.submit(effort="high")):
            self.assertEqual(["low", "high"], [a["effort"] for a in row["attempts"]])

    def test_repair_identity_model_prompt_and_retry_budget(self):
        self.submit()
        self.plan.update(kind="repair", stageId="fix", model="local/test-two")
        a, b = self.results(self.submit())
        self.assertEqual(2, len(a["attempts"]))
        self.assertEqual("local/test-two", b["attempts"][-1]["model"])
        self.plan.update(stageId="more")
        job = self.plan["jobs"][0]
        updated = self.store.publish(b"new\n" + Path(job["promptPath"]).read_bytes())
        job.update(promptPath=updated["path"], promptSha256=updated["sha256"])
        a, b = self.results(self.submit())
        self.assertEqual([3, 2], [len(x["attempts"]) for x in (a, b)])
        self.plan.update(stageId="last", model="local/test-three")
        a, b = self.results(self.submit())
        self.assertEqual(["failed", "returned"], [a["status"], b["status"]])

    def test_evidence_tamper_prevents_reuse(self):
        a, b = self.results(self.submit())
        Path(a["attempts"][0]["raw"]["path"]).write_bytes(b"changed")
        self.plan.update(kind="repair", stageId="fix")
        with self.assertRaises(ValueError):
            self.submit()

    def test_worker_state_is_outside_evidence_and_checkout(self):
        with dispatch.worker_directory(self.store) as directory:
            self.assertFalse(directory.is_relative_to(self.store.root))
            self.assertFalse(directory.is_relative_to(self.store.repo))
        for path in (self.store.root, self.store.repo):
            with patch.object(tempfile, "gettempdir", return_value=str(path)):
                with self.assertRaisesRegex(ValueError, "TMPDIR"), dispatch.worker_directory(self.store):
                    self.fail("unsafe temporary directory")

    def test_cancel_and_missing_cli(self):
        event = threading.Event()
        event.set()
        reply = self.submit(cancel=event)
        self.assertEqual("interrupted", reply["state"])
        self.assertEqual(["cancelled"] * 2, [r["status"] for r in self.results(reply)])
        with patch.dict(os.environ, {"PATH": ""}):
            with self.assertRaises((OSError, ValueError)):
                dispatch.cli_command()

    def test_validate_whole_plan_before_any_launch(self):
        first, second = self.plan["jobs"]
        for missing in ("snapshot", "jobs"):
            previous = self.plan.pop(missing)
            with self.assertRaises(ValueError):
                self.submit()
            self.plan[missing] = previous
        self.plan["jobs"] = [first]
        with self.assertRaisesRegex(ValueError, "missing required Deep"):
            self.submit()
        self.plan["jobs"] = [first, second]
        for changes in [dict(angle=None), dict(angle="one"), dict(assignedCells=[]),
                        dict(cellInventory="other"), dict(id="one"), dict(agentName="Frontend Reviewer"),
                        dict(agentName="Backend Review"), dict(resultKind="validator"),
                        dict(expected=first["expected"]), dict(promptSha256="0" * 64),
                        dict(expected=dict(second["expected"], snapshot_id="foreign")),
                        dict(expected=dict(second["expected"], reviewer_id="one")),
                        dict(promptPath=str(self.store.repo / "outside"))]:
            self.plan["jobs"][1] = {**second, **changes}
            with self.subTest(changes=changes), self.assertRaises((OSError, ValueError)):
                self.submit()
            self.assertFalse((self.store.root / "dispatch/run/stages/first").exists())

    def test_live_probe_only_with_fake_and_relocated_plugin(self):
        copy = self.base / "套件 folder"
        shutil.copytree(PLUGIN, copy)
        self.assertTrue(dispatch.doctor(copy, live=True, command=FAKE, model="local/probe")["ok"])
        agents = copy / "com.github.copilot/agents"
        shutil.copyfile(agents / "backend-reviewer.agent.md", agents / "extra.agent.md")
        with self.assertRaises(ValueError):
            dispatch.doctor(copy, command=FAKE)

    def test_wrong_identity_and_hidden_failures(self):
        job = self.plan["jobs"][0]
        for key in ("snapshot_id", "reviewer_id", "packet_id"):
            with self.assertRaises(ValueError):
                dispatch.normalized_result(canonical_json({**job["expected"], key: "wrong"}), job)
        for raw in (b"{}", b'{"a":1,"a":1}', b"", b"\xff", b'{"missing":', b"[]", b'{"inf":1e400}'):
            with self.assertRaises(ValueError):
                dispatch.normalized_result(raw, job)

