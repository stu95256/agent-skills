from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "workflows/review/skills/staged-review-workflow/scripts"
sys.path.insert(0, str(SCRIPTS))
import review_evidence as evidence
import review_finalize as finish
import review_snapshot as snapshot


@unittest.skipUnless(shutil.which("git"), "git is required")
class ReviewAutomationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.store = evidence.EvidenceStore(self.repo, self.base / "evidence")
        self.path = self.repo / "中文 file.txt"
        self.path.write_text("before\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base_sha = self.git("rev-parse", "HEAD").stdout.strip().decode()
        self.path.write_text("after\n", encoding="utf-8")
        self.git("add", ".")

    def git(self, *args: str) -> subprocess.CompletedProcess:
        result = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True)
        self.assertEqual(0, result.returncode, result.stderr)
        return result

    def publish(self, record: dict) -> dict:
        return self.store.publish(evidence.canonical_json(record))

    def stage(self, plan: dict, inputs: list[dict], kind: str, stage_id: str | None = None) -> None:
        stage_id = stage_id or kind
        jobs, outcomes = [], []
        for item in inputs:
            raw = item["raw"]
            normalized = self.publish({"record": finish.read_record(self.store, raw),
                                       "transformations": ["strip outer whitespace"], "raw_ref": raw})
            prompt = self.store.publish(("frozen prompt " + item["id"]).encode())
            job = {"id": item["id"], "agentName": "Frontend Review Validator" if kind == "validation" else "Frontend Reviewer",
                   "resultKind": "validator" if kind == "validation" else kind, "expected": item["expected"],
                   "promptPath": prompt["path"], "promptSha256": prompt["sha256"]}
            attempt = {"jobId": job["id"], "agentName": job["agentName"], "resultKind": job["resultKind"],
                       "expected": job["expected"], "promptSha256": job["promptSha256"], "status": "returned",
                       "raw": raw, "normalized": normalized}
            attempts = [*item.get("previous_attempts", []), attempt]
            result = self.publish({"jobId": job["id"], "status": "returned", "attempts": attempts})
            outcomes.append({"jobId": job["id"], "status": "returned", "attempts": len(attempts), "result": result})
            jobs.append(job)
            if kind == "primary":
                assignment = next(a for a in plan["preflight"]["assignments"] if a["seat_id"] == job["id"])
                assignment.update(normalized_path=normalized["path"], normalized_sha256=normalized["sha256"], normalized_size=normalized["size"])
        stage_plan = {"schema": "review-stage-v1", "repoPath": str(self.repo.resolve()), "storePath": str(self.store.root),
                      "runId": "test-run", "stageId": stage_id, "snapshotId": self.captured["snapshot_id"], "kind": kind, "jobs": jobs}
        manifest = {"schema": "review-stage-result-v1", "runId": "test-run", "stageId": stage_id,
                    "snapshotId": self.captured["snapshot_id"], "state": "settled", "plan": self.publish(stage_plan), "jobs": outcomes}
        refs = plan.setdefault("stage_manifests", [])
        # Refresh the test's synthetic primary stage after its raw finding fixture changes.
        refs[:] = [r for r in refs if finish.read_record(self.store, r)["stageId"] != stage_id]
        refs.append(self.publish(manifest))

    def primary_stage(self, plan: dict) -> None:
        inputs = []
        for assignment in plan["preflight"]["assignments"]:
            ref = {"path": assignment["raw_path"], "sha256": assignment["raw_sha256"],
                   "id": "sha256:" + assignment["raw_sha256"], "size": assignment["raw_size"]}
            expected = {k: assignment[k] for k in ("packet_id", "reviewer_id", "scope_id", "skill_used", "skill_path")}
            if plan["preflight"].get("profile") == "light":
                expected.update(review_profile="light", risk=assignment["risk"])
            inputs.append({"id": assignment["seat_id"], "raw": ref,
                           "expected": {**expected, "snapshot_id": self.captured["snapshot_id"]}})
        self.stage(plan, inputs, "primary")

    def staged(self) -> dict:
        self.captured = snapshot.capture_snapshot(self.store, "staged")
        self.snapshot_ref = self.publish(self.captured)
        return self.captured

    def plan(self, mode: str = "staged", risk: str | None = None) -> dict:
        if mode == "staged":
            snap = self.staged()
        else:
            self.captured = snapshot.capture_snapshot(self.store, "branch", target="master")
            self.snapshot_ref = self.publish(self.captured)
            snap = self.captured
        criteria = self.store.publish(b"Review correctness and all changed hunks")
        source = self.captured["files"][0]["new"]["content"]
        refs = [criteria, source]
        for file in snap["files"]:
            for side in ("base", "new"):
                item = file[side]
                if item and "content" in item and item["content"]["id"] not in {r["id"] for r in refs}:
                    refs.append(item["content"])
        if snap["patch"]["id"] not in {r["id"] for r in refs}:
            refs.append(snap["patch"])
        cells = [
            {"cell_id": "baseline-file" if index == 0 else f"baseline-file-{index}",
             "path": file["path"], "skill_used": "code-review-and-quality",
             "evidence_ids": [r["id"] for r in refs if r != criteria]}
            for index, file in enumerate(snap["files"])
        ]
        cell_ids = [cell["cell_id"] for cell in cells]
        pp = {"snapshot_id": snap["snapshot_id"], "git_identities": snap["git_identities"],
              "evidence_ids": [r["id"] for r in refs], "required_cells": cells, "assignments": []}
        if risk:
            pp["profile"] = "light"
        for seat in (("a",) if risk else ("a", "b")):
            assignment = {"seat_id": seat, "reviewer_id": seat, "packet_id": "packet-" + seat,
                          "scope_id": "scope", "skill_used": "code-review-and-quality", "skill_path": "/installed/SKILL.md",
                          "criteria_id": criteria["id"], "assigned_cells": cell_ids}
            record = {k: assignment[k] for k in ("packet_id", "reviewer_id", "scope_id", "skill_used", "skill_path")}
            record.update(snapshot_id=snap["snapshot_id"], status="completed", skill_read=True,
                          reviewed_scope=cell_ids, unreviewed_scope=[], findings=[], evidence=[], missing_evidence=[])
            if risk:
                assignment["risk"] = risk
                record.update(review_profile="light", risk=risk,
                              inspections={k: "checked before and after in the change" for k in cell_ids})
            ref = self.publish(record)
            assignment.update(raw_path=ref["path"], raw_sha256=ref["sha256"], raw_size=ref["size"])
            pp["assignments"].append(assignment)
        plan = {"schema": "review-finalize-v1", "snapshot": self.snapshot_ref,
                "preflight": pp, "evidence": refs, "candidates": [], "validations": [], "limits": []}
        self.primary_stage(plan)
        return plan

    def validate(self, plan: dict) -> None:
        ready = finish.prepare(self.store, plan)
        raw_ids = list(ready["accepted"].values())
        ids = ready["preflight"]["coverage_ids"]
        expected = dict(packet_id="coverage-packet", snapshot_id=self.captured["snapshot_id"],
                        scope_id="scope", pass_id="pass", batch_id="coverage", draft_id="draft")
        record = {**expected, "valid": True, "verdict_supported": False, "checked_ids": ids,
                  "unresolved_ids": [], "inspected_raw_ids": raw_ids,
                  "inspected_evidence_ids": plan["preflight"]["evidence_ids"], "finding_checks": [],
                  "errors": [], "missing_evidence": [], "input_id": ready["coverage_input_id"]}
        plan["validations"] = [{"job_id": "coverage", "kind": "coverage", "expected": expected,
                                "required_ids": ids, "raw": self.publish(record)}] if ids else []
        if ready["bundles"]:
            expected = {**expected, "packet_id": "claims-packet", "batch_id": "claims"}
            finding_checks = [{"finding_id": b["candidate_id"], "bundle_id": b["bundle_id"], "decision": "confirmed",
                               "deduplication_verified": True, "reason": "proved by pinned caller and change",
                               "evidence_refs": b["candidate"]["finding"]["evidence_refs"]} for b in ready["bundles"]]
            originals = {o["raw_id"] for b in ready["bundles"] for o in b["candidate"]["originals"]}
            record = {**record, **expected, "checked_ids": ready["candidate_ids"], "finding_checks": finding_checks,
                      "inspected_raw_ids": sorted(originals)}
            plan["validations"].append({"job_id": "claims", "kind": "claims", "expected": expected,
                                        "required_ids": ready["candidate_ids"], "raw": self.publish(record)})
        self.stage(plan, [{"id": j["job_id"], "raw": j["raw"], "expected": j["expected"]} for j in plan["validations"]], "validation")

    def add_finding(self, plan: dict, severity: str = "high", disposition: str = "publish") -> None:
        assignment = plan["preflight"]["assignments"][0]
        raw = json.loads(Path(assignment["raw_path"]).read_bytes())
        finding = {"finding_id": "raw-f1", "path": self.path.name, "line": 1, "line_side": "new",
                   "severity": severity, "finding_kind": "defect", "summary": "破壞呼叫契約", "trigger": "有效輸入",
                   "evidence_refs": [plan["evidence"][1]["id"]], "expected_behavior": "呼叫端要求保留原值",
                   "regression_evidence": "before/after", "counterevidence_checked": "caller has no guard",
                   "why_it_matters": "回傳錯誤結果", "recommended_fix": "保留契約", "confidence": "high", "is_blocking": severity == "high"}
        raw["findings"] = [finding]
        ref = self.publish(raw)
        assignment.update(raw_path=ref["path"], raw_sha256=ref["sha256"], raw_size=ref["size"])
        plan["candidates"] = [{"candidate_id": "candidate-1", "originals": [{"raw_id": ref["id"], "finding_id": "raw-f1"}],
                               "finding": finding, "disposition": disposition, "reason": "unsupported" if disposition == "drop" else ""}]
        self.primary_stage(plan)

    def test_staged_uses_index_bytes_ignores_worktree_and_never_writes_index(self) -> None:
        index = self.repo / ".git/index"
        before = index.read_bytes(), index.stat().st_mtime_ns
        self.path.write_text("unstaged secret\n", encoding="utf-8")
        snap = self.staged()
        self.assertEqual("ready", snap["state"])
        self.assertRegex(snap["snapshot_id"], r"^[0-9a-f]{16}$")
        self.assertEqual(snap["snapshot_id"], snapshot.verify_snapshot(self.store, self.snapshot_ref)["snapshot_id"])
        legacy = copy.deepcopy(snap)
        legacy["snapshot_id"] = snapshot.framed_hash([snap["git_identities"]["head"].encode(),
                                                       self.git("ls-files", "--stage", "-z").stdout,
                                                       self.store.verify_descriptor(snap["patch"])])
        self.assertEqual(legacy["snapshot_id"], snapshot.verify_snapshot(self.store, self.publish(legacy))["snapshot_id"])
        self.assertEqual(b"after\n", self.store.verify_descriptor(snap["files"][0]["new"]["content"]))
        self.assertNotIn(b"unstaged secret", self.store.verify_descriptor(snap["patch"]))
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns))
        self.assertTrue(snapshot.recheck(self.store, snap))
        self.git("add", ".")
        self.assertFalse(snapshot.recheck(self.store, snap))

    def test_unborn_empty_and_unresolved_index(self) -> None:
        unborn = self.base / "unborn"
        unborn.mkdir()
        subprocess.run(["git", "init", "-q", str(unborn)], check=True)
        store = evidence.EvidenceStore(unborn, self.base / "unborn-evidence")
        self.assertEqual("empty", snapshot.capture_snapshot(store, "staged")["state"])
        (unborn / "new.txt").write_text("new\n")
        subprocess.run(["git", "-C", str(unborn), "add", "."], check=True)
        snap = snapshot.capture_snapshot(store, "staged")
        self.assertTrue(snap["git_identities"]["head"].startswith("unborn:"))
        self.assertIsNone(snap["files"][0]["base"])
        with self.assertRaises(snapshot.SnapshotError):
            snapshot.entries(b"100644 " + b"a" * 40 + b" 2\tx\0", True)

    def test_staged_capture_retries_once_then_fails_on_repeated_movement(self) -> None:
        original = snapshot.Capture.git
        for repeated in (False, True):
            calls = 0
            def moving(cap, *args, **kwargs):
                nonlocal calls
                raw = original(cap, *args, **kwargs)
                if args == ("ls-files", "--stage", "-z"):
                    calls += 1
                    if calls == 2 or (repeated and calls == 4):
                        return raw + b"different raw index identity"
                return raw
            with patch.object(snapshot.Capture, "git", moving):
                if repeated:
                    with self.assertRaisesRegex(snapshot.SnapshotError, "both capture attempts"):
                        snapshot.capture_snapshot(self.store, "staged")
                else:
                    self.assertEqual("ready", snapshot.capture_snapshot(self.store, "staged")["state"])
            self.assertEqual(4, calls)

    def test_rename_deletion_mode_change_and_binary(self) -> None:
        self.git("mv", self.path.name, "renamed.txt")
        (self.repo / "binary.bin").write_bytes(b"\x00\xffbinary")
        self.git("add", ".")
        snap = self.staged()
        paths = {f["path"] for f in snap["files"]}
        self.assertIn("binary.bin", paths)
        self.assertIn("renamed.txt", paths)
        self.assertIn(b"GIT binary patch", self.store.verify_descriptor(snap["patch"]))
        self.git("commit", "-qm", "rename and binary")
        self.git("rm", "renamed.txt")
        deleted = self.staged()["files"][0]
        self.assertEqual("D", deleted["status"])
        self.assertIsNone(deleted["new"])

    def test_lockfiles_excluded_from_diff_blobs_and_context(self):
        self.git("checkout", "-qb", "feature")
        (self.repo / "app").mkdir()
        for name in snapshot.JS_LOCKFILES:
            path = self.repo / ("." if name == "package-lock.json" else "app") / name
            path.write_bytes(b"excluded-lock-content")
        self.git("add", ".")
        mixed = self.staged()
        self.assertEqual([self.path.name], [f["path"] for f in mixed["files"]])
        self.assertNotIn(b"excluded-lock-content", self.store.get(mixed["patch"]["id"]))
        snapshot.verify_snapshot(self.store, self.snapshot_ref)
        self.git("restore", "--staged", "--", self.path.name)
        self.assertEqual("empty", self.staged()["state"])
        self.git("commit", "-qm", "locks only")
        branch = snapshot.capture_snapshot(self.store, "branch", target="master")
        self.assertEqual("empty", branch["state"])
        snapshot.verify_snapshot(self.store, self.publish(branch))
        with self.assertRaisesRegex(snapshot.SnapshotError, "lockfile excluded"):
            snapshot.view(self.store, branch, ["app/yarn.lock"])

    def test_branch_ignores_index_and_ref_movement(self) -> None:
        self.git("checkout", "-qb", "feature")
        self.git("commit", "-qm", "contribution")
        snap = snapshot.capture_snapshot(self.store, "branch", target="master")
        self.assertRegex(snap["snapshot_id"], r"^[0-9a-f]{16}$")
        self.path.write_text("later staged\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "later")
        self.assertTrue(snapshot.recheck(self.store, snap))
        self.assertNotEqual(self.git("rev-parse", "HEAD").stdout.strip().decode(), snap["git_identities"]["source_sha"])
        self.assertEqual("unverified", snap["target_freshness"])
        self.assertEqual(self.base_sha, snap["git_identities"]["merge_base_sha"])
        self.git("checkout", "--detach")
        with self.assertRaises(snapshot.SnapshotError):
            snapshot.capture_snapshot(self.store, "branch", target="master")

    def test_branch_explicit_local_fetch_and_empty_endpoint_contribution(self) -> None:
        self.git("checkout", "-qb", "feature")
        self.git("commit", "-qm", "change")
        self.git("revert", "--no-edit", "HEAD")
        snap = snapshot.capture_snapshot(self.store, "branch", target="master")
        self.assertEqual([], snap["files"])
        self.assertTrue(snap["has_contribution"])
        self.assertEqual("ready", snap["state"])
        self.git("remote", "add", "fixture", str(self.repo))
        fetched = snapshot.capture_snapshot(self.store, "branch", target="master", fetch_remote="fixture")
        self.assertEqual("fetched", fetched["target_freshness"])
        self.assertEqual(self.base_sha, fetched["git_identities"]["target_sha"])
        snapshot.verify_snapshot(self.store, self.publish(fetched))

    def test_forged_snapshot_metadata_or_content_is_rejected(self) -> None:
        snap = self.staged()
        for change in ("id", "blob", "files"):
            candidate = copy.deepcopy(snap)
            if change == "id":
                candidate["snapshot_id"] = "made-up"
            elif change == "blob":
                candidate["files"][0]["new"]["content"] = self.store.publish(b"different source with valid receipt")
            else:
                candidate["files"] = []
            with self.subTest(change=change), self.assertRaises(snapshot.SnapshotError):
                snapshot.verify_snapshot(self.store, self.publish(candidate))

    def test_clean_review_requires_semantic_coverage_but_no_claim_agent(self) -> None:
        plan = self.plan()
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])
        self.validate(plan)
        manifest = finish.finalize(self.store, plan)
        self.assertEqual("Approve", manifest["verdict"])
        self.assertEqual(1, len(plan["validations"]))
        self.assertTrue(all(r["finding_ids"] == [] for r in manifest["raw_finding_inventory"]))
        text = finish.render_report(manifest)
        self.assertIn("Deep", text)
        self.assertIn("未發現已確認問題", text)
        self.assertNotIn("reviewer_id", text)

    def test_light_routine_skips_coverage_but_every_claim_needs_a_validator(self) -> None:
        plan = self.plan(risk="routine")
        manifest = finish.finalize(self.store, plan)
        self.assertEqual("Approve", manifest["verdict"])
        self.assertIn("輕量（Light）", finish.render_report(manifest))
        self.add_finding(plan)
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])
        self.validate(plan)
        self.assertEqual(["claims"], [v["kind"] for v in plan["validations"]])
        self.assertEqual("Request changes", finish.finalize(self.store, plan)["verdict"])
        self.path.write_text("different index\n", encoding="utf-8")
        self.git("add", ".")
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])

    def test_light_branch_requires_high_risk_coverage_and_binds_profile(self) -> None:
        self.git("checkout", "-qb", "topic")
        self.git("commit", "-qm", "topic")
        plan = self.plan("branch", risk="high")
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])
        self.validate(plan)
        self.assertEqual("Approve", finish.finalize(self.store, plan)["verdict"])
        plan["preflight"]["assignments"][0]["risk"] = "routine"
        with self.assertRaisesRegex(evidence.EvidenceError, "risk differs"):
            finish.prepare(self.store, plan)
        plan["preflight"]["profile"] = "deep"
        with self.assertRaisesRegex(evidence.EvidenceError, "profile differs"):
            finish.prepare(self.store, plan)

    def test_repair_cannot_lower_risk_or_relax_legacy_jobs(self) -> None:
        routine = {"resultKind": "primary", "agentName": "Frontend Reviewer",
                   "expected": {"review_profile": "light", "risk": "routine"}}
        high = {**routine, "expected": {**routine["expected"], "risk": "high"}}
        finish.check_primary_policy(routine, high)
        with self.assertRaisesRegex(ValueError, "worker or scope"):
            finish.check_primary_policy({**high, "agentName": "Frontend Security Reviewer"}, high)
        with self.assertRaisesRegex(ValueError, "worker or scope"):
            finish.check_primary_policy(high, {**high, "expected": {**high["expected"], "skill_used": "other"}})
        with self.assertRaisesRegex(evidence.EvidenceError, "lowered review risk"):
            finish.check_primary_policy(high, routine)
        with self.assertRaisesRegex(evidence.EvidenceError, "changed review profile"):
            finish.check_primary_policy({**routine, "expected": {}}, routine)
        with self.assertRaisesRegex(evidence.EvidenceError, "security review"):
            finish.check_primary_policy(routine, {**routine, "agentName": "Backend Security Reviewer"})

    def test_snapshot_view_selects_pinned_caller_even_after_local_fix(self) -> None:
        caller = self.repo / "caller.ts"
        caller.write_bytes(b"allowed(10, 10)\n")
        self.git("add", ".")
        self.git("commit", "-qm", "caller")
        self.path.write_bytes(b"n < limit\n")
        self.git("add", ".")
        self.path.write_bytes(b"n <= limit\n")
        snap = self.staged()
        caller.write_bytes(b"allowed(9, 10)\n")
        self.git("add", ".")
        summary = snapshot.view(self.store, snap, [])
        self.assertNotIn("new_entries", summary)
        self.assertEqual([self.path.name], [f["path"] for f in summary["files"]])
        files = snapshot.view(self.store, snap, [self.path.name, "caller.ts"])["files"]
        self.assertEqual(b"n < limit\n", self.store.verify_descriptor(files[0]["new"]["content"]))
        self.assertEqual(b"allowed(10, 10)\n", self.store.verify_descriptor(files[1]["new"]["content"]))
        with self.assertRaises(snapshot.SnapshotError):
            snapshot.view(self.store, snap, ["absent.ts"])
        self.assertFalse(snapshot.recheck(self.store, snap))

    def test_missing_backend_review_blocks_approval_despite_complete_frontend_baseline(self) -> None:
        self.git("checkout", "-qb", "feature")
        frontend_path = "frontend/Client.tsx"
        backend_path = "backend/api/response.proto"
        for path, content in (
            (frontend_path, "export const label = (response: Response) => response.displayName;\n"),
            (backend_path, 'syntax = "proto3";\nmessage Response { string display_name = 1; }\n'),
        ):
            file = self.repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        self.git("add", frontend_path, backend_path)

        for mode in ("staged", "branch"):
            with self.subTest(mode=mode):
                if mode == "branch":
                    self.git("commit", "-qm", "Change the response and its frontend caller")
                plan = self.plan(mode)
                plan["limits"] = ["Optional integration checks were not run"]
                self.validate(plan)
                self.assertEqual("Approve", finish.finalize(self.store, plan)["verdict"])

                missing_routing = copy.deepcopy(plan)
                missing_routing["required_gaps"] = [{
                    "path": backend_path, "reason": "Backend contract review required; backend routing is unavailable",
                }]
                self.assertTrue(finish.prepare(self.store, missing_routing)["preflight"]["mechanically_complete"])
                manifest = finish.finalize(self.store, missing_routing)
                self.assertEqual("Incomplete", manifest["verdict"])
                self.assertIn(f"{backend_path} — Backend contract review required", finish.render_report(manifest))

                missing_worker = copy.deepcopy(plan)
                cells = missing_worker["preflight"]["required_cells"]
                backend_cell = next(cell for cell in cells if cell["path"] == backend_path)
                cells.append({**backend_cell, "cell_id": "grpc-contract", "skill_used": "grpc-java"})
                self.validate(missing_worker)
                manifest = finish.finalize(self.store, missing_worker)
                self.assertEqual("Incomplete", manifest["verdict"])
                self.assertIn(f"{backend_path} — grpc-java", finish.render_report(manifest))

    def test_confirmed_findings_and_verdict_are_rendered_from_exact_fields(self) -> None:
        for severity, verdict in (("high", "Request changes"), ("low", "Comment")):
            plan = self.plan()
            self.add_finding(plan, severity)
            self.validate(plan)
            manifest = finish.finalize(self.store, plan)
            self.assertEqual(verdict, manifest["verdict"])
            self.assertEqual(1, len(manifest["confirmed_findings"]))
            self.assertIn("中文 file.txt", finish.render_report(manifest))

    def test_missing_mapping_fails_even_when_final_findings_would_be_empty(self) -> None:
        plan = self.plan()
        self.add_finding(plan)
        plan["candidates"] = []
        with self.assertRaisesRegex(evidence.EvidenceError, "missing candidate"):
            finish.prepare(self.store, plan)

    def test_stale_claims_and_coverage_cannot_be_reused(self) -> None:
        plan = self.plan()
        self.add_finding(plan)
        self.validate(plan)
        plan["candidates"][0]["finding"]["summary"] = "changed after validation"
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])
        self.assertEqual([], finish.finalize(self.store, plan)["confirmed_findings"])
        plan = self.plan()
        self.validate(plan)
        plan["preflight"]["required_cells"][0]["evidence_ids"].append(plan["evidence"][0]["id"])
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])

    def test_failed_child_duplicate_decisions_and_wrong_evidence_do_not_approve(self) -> None:
        plan = self.plan()
        self.validate(plan)
        for change in ("missing", "duplicate", "foreign", "unresolved"):
            variant = copy.deepcopy(plan)
            job = variant["validations"][0]
            record = finish.read_record(self.store, job["raw"])
            if change == "missing":
                job["raw"]["path"] = str(self.store.root / "missing")
            elif change == "duplicate":
                variant["validations"].append(copy.deepcopy(job))
            elif change == "foreign":
                record["inspected_evidence_ids"] = []
                job["raw"] = self.publish(record)
            else:
                record.update(valid=False, checked_ids=[], unresolved_ids=job["required_ids"])
                job["raw"] = self.publish(record)
            with self.subTest(change=change):
                self.assertEqual("Incomplete", finish.finalize(self.store, variant)["verdict"])

    def test_snapshot_change_keeps_confirmed_findings_and_blocks_approval(self) -> None:
        plan = self.plan()
        self.add_finding(plan)
        self.validate(plan)
        self.path.write_text("changed index\n")
        self.git("add", ".")
        manifest = finish.finalize(self.store, plan)
        self.assertEqual("Incomplete", manifest["verdict"])
        self.assertEqual(1, len(manifest["confirmed_findings"]))

    def test_branch_finalization_uses_pinned_objects_after_refs_move(self) -> None:
        self.git("checkout", "-qb", "feature")
        self.git("commit", "-qm", "contribution")
        plan = self.plan("branch")
        self.validate(plan)
        pinned = self.captured["git_identities"].copy()
        self.path.write_text("newer source\n")
        self.git("add", ".")
        self.git("commit", "-qm", "later")
        self.git("branch", "-f", "master", "HEAD")
        manifest = finish.finalize(self.store, plan)
        self.assertEqual("Approve", manifest["verdict"])
        self.assertEqual(pinned, manifest["git_identities"])

    def test_failed_latest_job_cannot_reuse_old_completed_raw_as_a_seat(self) -> None:
        plan = self.plan()
        stage = finish.read_record(self.store, plan["stage_manifests"][0])
        row = stage["jobs"][0]
        outcome = finish.read_record(self.store, row["result"])
        outcome["status"] = row["status"] = "failed"
        row["result"] = self.publish(outcome)
        plan["stage_manifests"][0] = self.publish(stage)
        ready = finish.prepare(self.store, plan)
        self.assertFalse(ready["preflight"]["mechanically_complete"])
        self.assertEqual(1, ready["preflight"]["coverage"][0]["count"])

    def test_superseded_finding_cannot_disappear_in_a_clean_repair(self) -> None:
        plan = self.plan()
        self.add_finding(plan)
        stage = finish.read_record(self.store, plan["stage_manifests"][0])
        row = stage["jobs"][0]
        outcome = finish.read_record(self.store, row["result"])
        prior = copy.deepcopy(outcome["attempts"][0])
        record = finish.read_record(self.store, prior["raw"])
        record["findings"] = []
        raw = self.publish(record)
        latest = {**prior, "raw": raw, "normalized": self.publish({"record": record, "transformations": ["strip outer whitespace"], "raw_ref": raw})}
        outcome["attempts"].append(latest)
        row["attempts"] = 2
        row["result"] = self.publish(outcome)
        plan["stage_manifests"][0] = self.publish(stage)
        assignment = plan["preflight"]["assignments"][0]
        for prefix in ("raw", "normalized"):
            for key in ("path", "sha256", "size"):
                assignment[prefix + "_" + key] = latest[prefix][key]
        plan["candidates"] = []
        with self.assertRaisesRegex(evidence.EvidenceError, "missing candidate"):
            finish.prepare(self.store, plan)

    def test_superseded_auxiliary_findings_require_mapping_and_claim_inspection(self) -> None:
        for history in ("stage", "attempt"):
            with self.subTest(history=history):
                plan = self.plan()
                self.add_finding(plan)
                candidate = plan["candidates"].pop()
                assignment = plan["preflight"]["assignments"][0]
                clean = finish.read_record(self.store, {
                    "id": "sha256:" + assignment["raw_sha256"], "path": assignment["raw_path"],
                    "sha256": assignment["raw_sha256"], "size": assignment["raw_size"]})
                clean["findings"] = []
                raw = self.publish(clean)
                assignment.update(raw_path=raw["path"], raw_sha256=raw["sha256"], raw_size=raw["size"])
                self.primary_stage(plan)
                expected = {"packet_id": "aux-packet", "snapshot_id": self.captured["snapshot_id"], "scope_id": "aux-scope"}
                record = {**expected, "status": "matched", "checks": [], "code_findings": [candidate["finding"]]}
                original = self.publish(record)
                self.stage(plan, [{"id": "aux", "raw": original, "expected": expected}], "auxiliary")
                stage = finish.read_record(self.store, plan["stage_manifests"][-1])
                prior = finish.read_record(self.store, stage["jobs"][0]["result"])["attempts"]
                record["code_findings"] = []
                latest = self.publish(record)
                item = {"id": "aux", "raw": latest, "expected": expected}
                if history == "attempt":
                    item["previous_attempts"] = prior
                self.stage(plan, [item], "auxiliary", "aux-repair" if history == "stage" else "auxiliary")
                plan["auxiliary"] = [{"raw": latest}]
                with self.assertRaisesRegex(evidence.EvidenceError, "missing candidate"):
                    finish.prepare(self.store, plan)
                candidate["originals"] = [{"raw_id": original["id"], "finding_id": candidate["finding"]["finding_id"]}]
                plan["candidates"] = [candidate]
                self.validate(plan)
                manifest = finish.finalize(self.store, plan)
                self.assertEqual("Request changes", manifest["verdict"])
                self.assertIn({"raw_id": original["id"], "finding_ids": [candidate["finding"]["finding_id"]]},
                              manifest["raw_finding_inventory"])
                claims = plan["validations"][1]
                decision = finish.read_record(self.store, claims["raw"])
                decision["inspected_raw_ids"] = [latest["id"]]
                claims["raw"] = self.publish(decision)
                self.stage(plan, [{"id": j["job_id"], "raw": j["raw"], "expected": j["expected"]}
                                  for j in plan["validations"]], "validation")
                self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])

    def test_degraded_primary_claim_survives_successful_clean_repair(self):
        plan = self.plan(risk="routine")
        original = copy.deepcopy(plan)
        self.add_finding(plan)
        row = plan["preflight"]["assignments"][0]
        partial = json.loads(Path(row["raw_path"]).read_bytes())
        partial.update(status="degraded", missing_evidence=["caller"])
        ref = self.publish(partial)
        row.update(raw_path=ref["path"], raw_sha256=ref["sha256"], raw_size=ref["size"])
        self.primary_stage(plan)
        # Another valid stage restores the seat, without repeating the claim.
        manifest = finish.read_record(self.store, original["stage_manifests"][0])
        stage_plan = finish.read_record(self.store, manifest["plan"])
        stage_plan["stageId"] = manifest["stageId"] = "repair"
        manifest["plan"] = self.publish(stage_plan)
        plan["stage_manifests"].append(self.publish(manifest))
        plan["preflight"] = original["preflight"]
        candidate, = plan["candidates"]
        candidate["originals"][0]["raw_id"] = ref["id"]
        plan["candidates"] = []
        with self.assertRaisesRegex(ValueError, "missing candidate"):
            finish.prepare(self.store, plan)
        plan["candidates"] = [candidate]
        self.validate(plan)
        self.assertEqual("Request changes", finish.finalize(self.store, plan)["verdict"])

    def test_retired_parent_keeps_audit_record_without_blocking_replacement_quorum(self) -> None:
        for status in ("blocked", "completed", "failed"):
            with self.subTest(status=status):
                plan = self.plan()
                parent = copy.deepcopy(plan["preflight"]["assignments"][0])
                parent.update(seat_id="parent", packet_id="parent-packet",
                              retired={"reason": "Split into bounded replacement work", "replacement_seat_ids": ["a"]})
                raw = json.loads(Path(parent["raw_path"]).read_bytes())
                raw.update(packet_id=parent["packet_id"], status="completed" if status == "failed" else status)
                if status == "blocked":
                    raw.update(reviewed_scope=[], unreviewed_scope=["baseline-file"])
                ref = self.publish(raw)
                parent.update(raw_path=ref["path"], raw_sha256=ref["sha256"], raw_size=ref["size"])
                plan["preflight"]["assignments"].append(parent)
                self.primary_stage(plan)
                if status == "failed":
                    stage = finish.read_record(self.store, plan["stage_manifests"][0])
                    row = stage["jobs"][-1]
                    outcome = finish.read_record(self.store, row["result"])
                    outcome["status"] = row["status"] = "failed"
                    row["result"] = self.publish(outcome)
                    plan["stage_manifests"][0] = self.publish(stage)
                    for prefix in ("raw", "normalized"):
                        for key in ("path", "sha256", "size"):
                            parent.pop(prefix + "_" + key)
                self.validate(plan)
                ready = finish.prepare(self.store, plan)
                self.assertEqual({"a", "b"}, set(ready["accepted"]))
                self.assertEqual(["a", "b"], ready["preflight"]["coverage"][0]["seat_ids"])
                self.assertTrue(ready["preflight"]["records"][-1]["retired"])
                self.assertEqual("Approve", finish.finalize(self.store, plan)["verdict"])
                del parent["retired"]
                with self.assertRaisesRegex(ValueError, "unique seat/reviewer"):
                    finish.prepare(self.store, plan)

    def test_merged_originals_require_explicit_semantic_verification(self) -> None:
        plan = self.plan()
        self.add_finding(plan)
        assignment = plan["preflight"]["assignments"][1]
        raw = json.loads(Path(assignment["raw_path"]).read_bytes())
        finding = copy.deepcopy(plan["candidates"][0]["finding"])
        finding["finding_id"] = "raw-f2"
        raw["findings"] = [finding]
        ref = self.publish(raw)
        assignment.update(raw_path=ref["path"], raw_sha256=ref["sha256"], raw_size=ref["size"])
        plan["candidates"][0]["originals"].append({"raw_id": ref["id"], "finding_id": "raw-f2"})
        self.primary_stage(plan)
        self.validate(plan)
        self.assertEqual("Request changes", finish.finalize(self.store, plan)["verdict"])
        job = plan["validations"][1]
        record = finish.read_record(self.store, job["raw"])
        record["finding_checks"][0]["deduplication_verified"] = False
        job["raw"] = self.publish(record)
        self.stage(plan, [{"id": j["job_id"], "raw": j["raw"], "expected": j["expected"]} for j in plan["validations"]], "validation")
        self.assertEqual("Incomplete", finish.finalize(self.store, plan)["verdict"])

    def test_confirmed_dropped_claim_is_reported_and_blocks_verdict(self) -> None:
        plan = self.plan()
        self.add_finding(plan, disposition="drop")
        self.validate(plan)
        manifest = finish.finalize(self.store, plan)
        self.assertEqual("Incomplete", manifest["verdict"])
        self.assertEqual(1, len(manifest["confirmed_findings"]))

    def test_duplicate_and_unverified_root_cause_merges_fail(self) -> None:
        plan = self.plan()
        self.add_finding(plan)
        duplicate = copy.deepcopy(plan["candidates"][0])
        duplicate["candidate_id"] = "duplicate"
        plan["candidates"].append(duplicate)
        with self.assertRaisesRegex(evidence.EvidenceError, "ambiguous"):
            finish.prepare(self.store, plan)

    def test_manifest_omission_and_changed_normalized_records_are_rejected(self) -> None:
        plan = self.plan()
        variant = copy.deepcopy(plan)
        variant["preflight"]["assignments"].pop()
        with self.assertRaisesRegex(evidence.EvidenceError, "omits/adds"):
            finish.prepare(self.store, variant)
        stage = finish.read_record(self.store, plan["stage_manifests"][0])
        outcome = finish.read_record(self.store, stage["jobs"][0]["result"])
        altered = finish.read_record(self.store, outcome["attempts"][0]["normalized"])
        altered["record"]["status"] = "blocked"
        outcome["attempts"][0]["normalized"] = self.publish(altered)
        stage["jobs"][0]["result"] = self.publish(outcome)
        plan["stage_manifests"][0] = self.publish(stage)
        with self.assertRaisesRegex(evidence.EvidenceError, "normalized result differs"):
            finish.prepare(self.store, plan)

    def test_claim_rejection_and_unresolved_decisions(self) -> None:
        plan = self.plan()
        self.add_finding(plan, disposition="drop")
        self.validate(plan)
        for decision, verdict in (("rejected", "Approve"), ("unresolved", "Incomplete")):
            variant = copy.deepcopy(plan)
            job = variant["validations"][1]
            record = finish.read_record(self.store, job["raw"])
            record["finding_checks"][0]["decision"] = decision
            if decision == "unresolved":
                record.update(valid=False, checked_ids=[], unresolved_ids=job["required_ids"])
            job["raw"] = self.publish(record)
            self.stage(variant, [{"id": j["job_id"], "raw": j["raw"], "expected": j["expected"]} for j in variant["validations"]], "validation")
            with self.subTest(decision=decision):
                self.assertEqual(verdict, finish.finalize(self.store, variant)["verdict"])

    def test_corrupt_sources_and_missing_baseline_paths_fail_before_dispatch(self) -> None:
        plan = self.plan()
        variant = copy.deepcopy(plan)
        variant["preflight"]["required_cells"][0]["path"] = "not-reviewed.txt"
        with self.assertRaisesRegex(evidence.EvidenceError, "baseline"):
            finish.prepare(self.store, variant)
        Path(plan["evidence"][1]["path"]).write_bytes(b"corrupted")
        with self.assertRaises(evidence.EvidenceError):
            finish.prepare(self.store, plan)

    def test_cli_publishes_immutable_manifest_and_report_outside_checkout(self) -> None:
        plan = self.plan()
        self.validate(plan)
        path = self.store.root / "finalize-plan.json"
        path.write_bytes(evidence.canonical_json(plan))
        result = subprocess.run([sys.executable, str(SCRIPTS / "review_finalize.py"), "finalize", "--repo", str(self.repo),
                                 "--store", str(self.store.root), "--plan", str(path)], capture_output=True)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual("Approve", output["verdict"])
        self.store.verify_descriptor(output["manifest"])
        self.assertIn("審查報告", self.store.verify_descriptor(output["report"]).decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
