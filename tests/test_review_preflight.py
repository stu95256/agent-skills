from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "workflows/review/skills/staged-review-workflow/scripts/review_preflight.py"
spec = importlib.util.spec_from_file_location("review_preflight", SCRIPT)
assert spec is not None and spec.loader is not None
precheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(precheck)


class ReviewPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.plan = {
            "snapshot_id": "snap", "git_identities": {"source_sha": "pinned"},
            "evidence_ids": ["source"],
            "required_cells": [{"cell_id": c, "skill_used": "baseline"} for c in ("a", "b")],
            "assignments": [],
        }
        self.records: dict[str, dict] = {}
        for seat in ("one", "two"):
            assignment = {
                "seat_id": seat, "reviewer_id": seat, "packet_id": "p-" + seat,
                "scope_id": "scope", "skill_used": "baseline", "skill_path": "/skill/SKILL.md",
                "assigned_cells": ["a", "b"],
            }
            record = {key: assignment[key] for key in precheck.IDENTITY_FIELDS}
            record.update(snapshot_id="snap", status="completed", skill_read=True,
                          reviewed_scope=["a", "b"], unreviewed_scope=[], findings=[])
            self.records[seat] = record
            self.plan["assignments"].append(assignment)
            self.publish(seat)

    def publish(self, seat: str, raw: bytes | None = None) -> None:
        raw = json.dumps(self.records[seat]).encode() if raw is None else raw
        path = self.base / (seat + ".json")
        path.write_bytes(raw)
        assignment = next(a for a in self.plan["assignments"] if a["seat_id"] == seat)
        assignment.update(raw_path=path.name, raw_sha256=hashlib.sha256(raw).hexdigest(), raw_size=len(raw))

    def check(self) -> dict:
        return precheck.preflight(self.plan, self.base)

    def test_complete_clean_review_needs_no_optional_markers(self) -> None:
        before = {p: p.read_bytes() for p in self.base.iterdir()}
        result = self.check()
        self.assertTrue(result["mechanically_complete"])
        self.assertEqual([2, 2], [c["count"] for c in result["coverage"]])
        self.assertEqual(before, {p: p.read_bytes() for p in self.base.iterdir()})
        self.assertNotIn("verdict", result)

    def test_omitted_profile_has_the_same_quorum_and_coverage_as_deep(self) -> None:
        self.plan["assignments"].pop()
        default = self.check()
        self.assertEqual("deep", default["profile"])
        self.assertEqual(2, default["required_seats"])
        self.assertEqual(["a", "b"], default["coverage_ids"])
        self.assertFalse(default["mechanically_complete"])
        self.plan["profile"] = "deep"
        self.assertEqual(default, self.check())

    def test_light_aliases_preserve_exact_packet_identity(self) -> None:
        self.plan["assignments"].pop()
        self.plan["assignments"][0]["risk"] = "high"
        record = self.records["one"]
        record.update(risk="high", inspections={"a": "caller guard", "b": "limit inclusive"})
        for spelling in ("light", "輕量", "standard"):
            self.plan["profile"] = record["review_profile"] = spelling
            self.publish("one")
            result = self.check()
            self.assertTrue(result["mechanically_complete"])
            self.assertEqual("light", result["profile"])
            self.assertEqual(1, result["required_seats"])
            self.assertEqual(["a", "b"], result["coverage_ids"])
        self.plan["profile"] = "light"
        self.assertFalse(self.check()["mechanically_complete"])

    def test_light_requires_traces_for_exact_cells_and_preserves_missing_scope(self) -> None:
        self.plan["profile"] = "light"
        self.plan["assignments"].pop()
        a = self.plan["assignments"][0]
        with self.assertRaises(precheck.PreflightError):
            self.check()
        a["risk"] = "routine"
        r = self.records["one"]
        r.update(review_profile="light", risk="routine")
        for bad in (None, {}, {"a": "caller"}, {"a": "caller", "b": " "}, {"a": "caller", "b": "limit", "c": "extra"}):
            r["inspections"] = bad
            self.publish("one")
            self.assertFalse(self.check()["mechanically_complete"])
        r["inspections"] = {"a": "caller guard", "b": "limit inclusive"}
        self.publish("one")
        self.assertTrue(self.check()["mechanically_complete"])
        self.assertEqual([], self.check()["coverage_ids"])
        a["assigned_cells"] = r["reviewed_scope"] = ["a"]
        del r["inspections"]["b"]
        self.publish("one")
        self.assertEqual(["b"], self.check()["coverage_gaps"])
        a["risk"] = r["risk"] = "high"
        self.publish("one")
        self.assertEqual(["a"], self.check()["coverage_ids"])

    def test_quick_and_unknown_profiles_cannot_produce_an_approval_plan(self) -> None:
        for profile in ("quick", "lite", "", None, [], True):
            self.plan["profile"] = profile
            with self.assertRaises(precheck.PreflightError):
                self.check()

    def test_disjoint_assignments_do_not_satisfy_redundant_coverage(self) -> None:
        for seat, cell in (("one", "a"), ("two", "b")):
            assignment = next(a for a in self.plan["assignments"] if a["seat_id"] == seat)
            assignment["assigned_cells"] = [cell]
            self.records[seat]["reviewed_scope"] = [cell]
            self.publish(seat)
        self.assertEqual(["a", "b"], self.check()["coverage_gaps"])

    def test_retries_and_replayed_reviewer_ids_cannot_add_seats(self) -> None:
        for field in ("seat_id", "reviewer_id"):
            plan = copy.deepcopy(self.plan)
            duplicate = copy.deepcopy(plan["assignments"][0])
            duplicate["seat_id" if field == "reviewer_id" else "reviewer_id"] = "replacement"
            plan["assignments"].append(duplicate)
            with self.subTest(field=field), self.assertRaises(precheck.PreflightError):
                precheck.preflight(plan, self.base)

    def test_retirement_requires_active_replacements_covering_the_same_skill_and_scope(self) -> None:
        parent = copy.deepcopy(self.plan["assignments"][0])
        parent.update(seat_id="parent", retired={"reason": "Split", "replacement_seat_ids": ["one"]})
        self.plan["assignments"].append(parent)
        self.assertTrue(self.check()["mechanically_complete"])
        cases = [None, {}, {"reason": "", "replacement_seat_ids": ["one"]},
                 {"reason": "Split", "replacement_seat_ids": []},
                 {"reason": "Split", "replacement_seat_ids": ["missing"]},
                 {"reason": "Split", "replacement_seat_ids": ["parent"]}]
        for retirement in cases:
            variant = copy.deepcopy(self.plan)
            variant["assignments"][-1]["retired"] = retirement
            with self.subTest(retirement=retirement), self.assertRaises(precheck.PreflightError):
                precheck.preflight(variant, self.base)
        for change in ("scope", "skill", "retired"):
            variant = copy.deepcopy(self.plan)
            replacement = variant["assignments"][0]
            if change == "scope":
                replacement["assigned_cells"] = ["a"]
            elif change == "skill":
                variant["required_cells"].append({"cell_id": "specialist", "skill_used": "specialist"})
                replacement.update(skill_used="specialist", assigned_cells=["specialist"])
            else:
                replacement["retired"] = {"reason": "Split again", "replacement_seat_ids": ["two"]}
            with self.subTest(change=change), self.assertRaises(precheck.PreflightError):
                precheck.preflight(variant, self.base)

    def test_retired_parent_cannot_supply_missing_replacement_coverage(self) -> None:
        parent = copy.deepcopy(self.plan["assignments"][0])
        parent.update(seat_id="parent", retired={"reason": "Split", "replacement_seat_ids": ["one"]})
        self.plan["assignments"].append(parent)
        self.records["one"].update(status="blocked", reviewed_scope=["a"], unreviewed_scope=["b"])
        self.publish("one")
        report = self.check()
        self.assertFalse(report["mechanically_complete"])
        self.assertEqual([1, 1], [c["count"] for c in report["coverage"]])
        self.assertFalse(report["records"][-1]["eligible"])

    def test_split_replacements_collectively_cover_parent_without_counting_it(self) -> None:
        parent = copy.deepcopy(self.plan["assignments"][0])
        parent.update(seat_id="parent", retired={"reason": "Split", "replacement_seat_ids": ["one", "shard-b"]})
        sibling = copy.deepcopy(self.plan["assignments"][0])
        sibling.update(seat_id="shard-b", reviewer_id="shard-b", packet_id="p-shard-b", assigned_cells=["b"])
        self.plan["assignments"].extend([parent, sibling])
        self.plan["assignments"][0]["assigned_cells"] = ["a"]
        self.records["one"].update(reviewed_scope=["a"])
        self.publish("one")
        self.records["shard-b"] = {**self.records["one"], "reviewer_id": "shard-b", "packet_id": "p-shard-b",
                                   "reviewed_scope": ["b"]}
        self.publish("shard-b")
        report = self.check()
        self.assertTrue(report["mechanically_complete"])
        self.assertEqual([["one", "two"], ["two", "shard-b"]], [c["seat_ids"] for c in report["coverage"]])

    def test_blocked_partial_wrong_identity_and_missing_criteria_do_not_count(self) -> None:
        cases = [
            {"status": "blocked"}, {"missing_evidence": ["caller"]}, {"snapshot_id": "foreign"}, {"packet_id": "foreign"},
            {"source_sha": "moving"}, {"skill_read": False},
            {"reviewed_scope": ["a"], "unreviewed_scope": ["b"]},
            {"reviewed_scope": ["a", "a"]}, {"reviewed_scope": ["a", "foreign"]},
            {"delivery": {"complete": False}}, {"finding_count": 1},
        ]
        original = copy.deepcopy(self.records["one"])
        for changes in cases:
            self.records["one"] = dict(original, **changes)
            self.publish("one")
            with self.subTest(changes=changes):
                result = self.check()
                self.assertFalse(result["records"][0]["eligible"])
                self.assertFalse(result["mechanically_complete"])

    def test_lossless_fence_bom_and_injected_criteria_are_accepted(self) -> None:
        self.records["one"].update(skill_read=False, skill_criteria_injected=True)
        raw = b"\xef\xbb\xbf \n```json\n" + json.dumps(self.records["one"]).encode() + b"\n```\n"
        self.publish("one", raw)
        result = self.check()
        self.assertTrue(result["mechanically_complete"])
        self.assertEqual(self.records["one"], result["records"][0]["normalized"])
        self.assertEqual(3, len(result["records"][0]["normalization_log"]))

    def test_ambiguous_truncated_duplicate_or_non_json_outputs_are_rejected(self) -> None:
        raw = json.dumps(self.records["one"]).encode()
        cases = [raw[:-1], raw + raw, b'{' + b'"status":"completed","status":"blocked"}',
                 b"explanation\n```json\n" + raw + b"\n```", b"Agent completed with no output",
                 b'{"optional":NaN}', b'[]', raw.replace(b'"findings": []', b'"findings": null')]
        for candidate in cases:
            self.publish("one", candidate)
            with self.subTest(candidate=candidate[:80]):
                self.assertFalse(self.check()["records"][0]["eligible"])

    def test_changed_or_missing_raw_bytes_fail_receipt_verification(self) -> None:
        (self.base / "one.json").write_bytes(b"{}")
        self.assertIn("hash/size", self.check()["records"][0]["errors"][0])
        (self.base / "one.json").unlink()
        self.assertFalse(self.check()["records"][0]["eligible"])

    def test_wrong_skill_unknown_evidence_and_missing_findings_fail(self) -> None:
        self.records["one"]["findings"] = [{"finding_id": "f", "evidence_refs": ["unknown"]}]
        self.publish("one")
        self.assertFalse(self.check()["records"][0]["eligible"])
        self.records["one"]["findings"][0]["evidence_refs"] = ["source"]
        self.publish("one")
        self.assertTrue(self.check()["records"][0]["eligible"])
        self.records["one"]["skill_used"] = "other"
        self.publish("one")
        self.assertFalse(self.check()["records"][0]["eligible"])
        del self.records["two"]["findings"]
        self.publish("two")
        self.assertFalse(self.check()["records"][1]["eligible"])

    def test_cli_exit_status_reports_gaps_and_invalid_plans(self) -> None:
        path = self.base / "plan.json"
        for expected, plan in ((0, self.plan), (1, dict(self.plan, assignments=[])), (2, {})):
            path.write_text(json.dumps(plan), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--plan", str(path)], capture_output=True, text=True)
            with self.subTest(expected=expected):
                self.assertEqual(expected, result.returncode, result.stderr)
                json.loads(result.stderr if expected == 2 else result.stdout)


if __name__ == "__main__":
    unittest.main()
