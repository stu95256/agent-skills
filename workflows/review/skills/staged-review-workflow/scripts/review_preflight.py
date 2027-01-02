#!/usr/bin/env python3
"""Read-only mechanical precheck; never establishes claim truth or independence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from typing import Any


class PreflightError(ValueError):
    """An input cannot be interpreted without inventing review content."""


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PreflightError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise PreflightError(f"non-JSON constant: {value}")


def finite_number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise PreflightError("non-finite JSON number")
    return number


def load_object(text: str) -> dict[str, Any]:
    value = json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant, parse_float=finite_number)
    if not isinstance(value, dict):
        raise PreflightError("expected one JSON object")
    return value


def normalize(raw: bytes) -> tuple[dict[str, Any], list[str]]:
    text = raw.decode("utf-8-sig")
    log = ["remove UTF-8 BOM"] if raw.startswith(b"\xef\xbb\xbf") else []
    if text != text.strip():
        log.append("strip outer whitespace")
    text = text.strip()
    fence = re.fullmatch(r"```(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n```", text)
    if fence:
        text = fence[1]
        log.append("unwrap one complete JSON fence")
    return load_object(text), log


def string_ids(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) or not x for x in value):
        raise PreflightError(f"{label} must be a string-ID array")
    if len(value) != len(set(value)):
        raise PreflightError(f"duplicate IDs in {label}")
    return value


IDENTITY_FIELDS = ("packet_id", "reviewer_id", "scope_id", "skill_used", "skill_path")
SEATS = {"light": 1, "deep": 2, "4": 4, "8": 8}


def profile_name(value: Any) -> str:
    # Preserve the original spelling in frozen packets and compare echoes exactly.
    # Only the policy and report use the current name.
    if value in ("standard", "輕量"):
        return "light"
    if not isinstance(value, str) or value not in SEATS:
        raise PreflightError("choose 1, 2, 4 or 8 reviews")
    return value


def validate_plan(plan: dict[str, Any]) -> dict[str, str]:
    profile = profile_name(plan.get("profile", "deep"))
    if not isinstance(plan.get("snapshot_id"), str) or not plan["snapshot_id"]:
        raise PreflightError("snapshot_id is required")
    cells = plan.get("required_cells")
    assignments = plan.get("assignments")
    if not isinstance(cells, list) or not isinstance(assignments, list):
        raise PreflightError("required_cells and assignments must be arrays")
    skills: dict[str, str] = {}
    for cell in cells:
        if not isinstance(cell, dict) or any(not isinstance(cell.get(k), str) or not cell[k] for k in ("cell_id", "skill_used")):
            raise PreflightError("each required cell needs cell_id and skill_used")
        if cell["cell_id"] in skills:
            raise PreflightError("duplicate required cell")
        skills[cell["cell_id"]] = cell["skill_used"]
    seats: set[str] = set()
    reviewers: set[str] = set()
    for assignment in assignments:
        if not isinstance(assignment, dict):
            raise PreflightError("assignment must be an object")
        if profile == "light" and assignment.get("risk") not in ("routine", "high"):
            raise PreflightError("light assignments require routine or high risk")
        for key in (*IDENTITY_FIELDS, "seat_id"):
            if not isinstance(assignment.get(key), str) or not assignment[key]:
                raise PreflightError(f"assignment requires {key}")
        retired = assignment.get("retired")
        if "retired" in assignment and (not isinstance(retired, dict)
                or not isinstance(retired.get("reason"), str) or not retired["reason"].strip()):
            raise PreflightError("retired assignment requires a nonempty reason")
        if assignment["seat_id"] in seats or (retired is None and assignment["reviewer_id"] in reviewers):
            raise PreflightError("one selected attempt per unique seat/reviewer is required")
        seats.add(assignment["seat_id"])
        if retired is None:
            reviewers.add(assignment["reviewer_id"])
        assigned = string_ids(assignment.get("assigned_cells"), "assigned_cells")
        if not assigned or any(skills.get(cell) != assignment["skill_used"] for cell in assigned):
            raise PreflightError("assigned cells must belong to the assignment Skill")
    by_seat = {a["seat_id"]: a for a in assignments}
    for assignment in assignments:
        if "retired" not in assignment:
            continue
        replacements = string_ids(assignment["retired"].get("replacement_seat_ids"), "replacement_seat_ids")
        if not replacements or any(seat not in by_seat or "retired" in by_seat[seat]
                or by_seat[seat]["skill_used"] != assignment["skill_used"] for seat in replacements):
            raise PreflightError("retirement requires active replacement seats using the same Skill")
        covered = {cell for seat in replacements for cell in by_seat[seat]["assigned_cells"]}
        if not set(assignment["assigned_cells"]) <= covered:
            raise PreflightError("replacement seats do not cover the retired assignment scope")
    identities = plan.get("git_identities", {})
    if not isinstance(identities, dict) or any(not isinstance(v, str) or not v for v in identities.values()):
        raise PreflightError("git_identities must map fields to pinned strings")
    string_ids(plan.get("evidence_ids", []), "evidence_ids")
    return skills


def check_response(record: dict[str, Any], assignment: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    errors = [f"mismatched {key}" for key in IDENTITY_FIELDS if record.get(key) != assignment[key]]
    if "execution_status" in assignment and assignment["execution_status"] != "returned":
        errors.append("submitted job did not return successfully")
    if record.get("snapshot_id") != plan["snapshot_id"]:
        errors.append("mismatched snapshot_id")
    for key, expected in plan.get("git_identities", {}).items():
        if key in record and record[key] != expected:
            errors.append(f"contradictory Git echo: {key}")
    if record.get("status") != "completed":
        errors.append("status is not completed")
    if record.get("missing_evidence"):
        errors.append("missing required evidence")
    if record.get("skill_read") is not True and record.get("skill_criteria_injected") is not True:
        errors.append("missing criteria provenance")
    reviewed = string_ids(record.get("reviewed_scope"), "reviewed_scope")
    unreviewed = string_ids(record.get("unreviewed_scope"), "unreviewed_scope")
    if set(reviewed) & set(unreviewed) or set(reviewed + unreviewed) != set(assignment["assigned_cells"]):
        errors.append("scope arrays do not partition the assignment")
    if unreviewed:
        errors.append("unreviewed assigned cells")
    if profile_name(plan.get("profile", "deep")) == "light":
        if record.get("review_profile") != plan["profile"] or record.get("risk") != assignment["risk"]:
            errors.append("review profile or risk differs from assignment")
        traces = record.get("inspections")
        if (not isinstance(traces, dict) or set(traces) != set(reviewed)
                or any(not isinstance(v, str) or not v.strip() for v in traces.values())):
            errors.append("light requires an inspection trace for every reviewed cell")
    findings = record.get("findings")
    if not isinstance(findings, list) or any(not isinstance(f, dict) for f in findings):
        raise PreflightError("explicit findings array is required")
    string_ids([f.get("finding_id") for f in findings], "finding IDs")
    known_evidence = set(plan.get("evidence_ids", []))
    for finding in findings:
        refs = string_ids(finding.get("evidence_refs"), "finding evidence_refs")
        if not refs or not set(refs) <= known_evidence:
            errors.append(f"unresolved evidence IDs for {finding['finding_id']}")
    if isinstance(record.get("delivery"), dict) and record["delivery"].get("complete") is False:
        errors.append("explicit partial delivery")
    for key, actual in (("finding_count", len(findings)), ("reviewed_count", len(reviewed))):
        if key in record and (type(record[key]) is not int or record[key] != actual):
            errors.append(f"contradictory {key}")
    return errors


def preflight(plan: dict[str, Any], base: Path) -> dict[str, Any]:
    skills = validate_plan(plan)
    seats: dict[str, list[str]] = {cell: [] for cell in skills}
    results: list[dict[str, Any]] = []
    for assignment in plan["assignments"]:
        result: dict[str, Any] = {"seat_id": assignment["seat_id"], "reviewer_id": assignment["reviewer_id"],
                                  "eligible": False, "retired": "retired" in assignment}
        try:
            if not isinstance(assignment.get("raw_path"), str) or not assignment["raw_path"]:
                raise PreflightError("raw_path is unavailable")
            raw_path = (base / assignment["raw_path"]).resolve()
            raw = raw_path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            result.update(raw_path=str(raw_path), raw_sha256=digest, raw_size=len(raw))
            if assignment.get("raw_sha256") != digest or type(assignment.get("raw_size")) is not int or assignment["raw_size"] != len(raw):
                raise PreflightError("raw hash/size differs from persisted receipt")
            record, log = normalize(raw)
            canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
            result.update(normalized=record, normalization_log=log, normalized_sha256=hashlib.sha256(canonical).hexdigest())
            if "normalized_path" in assignment:
                normalized_raw = (base / assignment["normalized_path"]).read_bytes()
                if (hashlib.sha256(normalized_raw).hexdigest() != assignment.get("normalized_sha256")
                        or len(normalized_raw) != assignment.get("normalized_size")):
                    raise PreflightError("normalized hash/size differs from persisted receipt")
                persisted = load_object(normalized_raw.decode("utf-8-sig"))
                if persisted.get("record") != record:
                    raise PreflightError("normalized record differs from parsed raw output")
                # The two helpers use different wording for the same BOM operation.
                transforms = [x.replace("remove UTF-8 BOM", "strip BOM") for x in log]
                if persisted.get("transformations") != transforms:
                    raise PreflightError("normalization transformation log differs")
                ref = persisted.get("raw_ref", {})
                if not isinstance(ref, dict) or ref.get("sha256") != digest or ref.get("size") != len(raw) or ref.get("id") != "sha256:" + digest:
                    raise PreflightError("normalized raw_ref differs from original raw output")
            errors = check_response(record, assignment, plan)
            result.update(errors=errors, eligible=not errors and not result["retired"])
            if result["eligible"]:
                for cell in record["reviewed_scope"]:
                    seats[cell].append(assignment["seat_id"])
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            result["errors"] = [str(exc)]
        results.append(result)
    profile = profile_name(plan.get("profile", "deep"))
    gaps = [cell for cell, ids in seats.items() if len(ids) < SEATS[profile]]
    coverage_ids = set(skills) if profile != "light" else {
        cell for a in plan["assignments"] if a.get("risk") == "high" or "retired" in a
        for cell in a["assigned_cells"]
    }
    return {
        "profile": profile, "required_seats": SEATS[profile], "coverage_ids": sorted(coverage_ids),
        "snapshot_id": plan["snapshot_id"], "records": results,
        "raw_finding_inventory": [
            {"raw_id": "sha256:" + r["raw_sha256"],
             "finding_ids": [f["finding_id"] for f in r["normalized"]["findings"]]}
            for r in results if r["eligible"]
        ],
        "coverage": [{"cell_id": cell, "skill_used": skills[cell], "seat_ids": ids, "count": len(ids)} for cell, ids in seats.items()],
        "coverage_gaps": gaps,
        "mechanically_complete": not gaps and all(r["eligible"] or r["retired"] for r in results),
        "limits": "Does not prove source provenance, criteria inspection, independence, finding truth or final approval.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        plan = load_object(args.plan.read_text(encoding="utf-8-sig"))
        report = preflight(plan, args.plan.resolve().parent)
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 0 if report["mechanically_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
