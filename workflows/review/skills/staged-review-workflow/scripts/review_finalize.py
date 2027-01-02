#!/usr/bin/env python3
"""Build frozen validation inputs and finalize a review without a final agent."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import re
from pathlib import Path, PurePosixPath
import sys
from typing import Any

from review_evidence import EvidenceError, EvidenceStore, canonical_json, digest
from review_preflight import SEATS, load_object, normalize, preflight, profile_name, string_ids
from review_snapshot import recheck, verify_snapshot
from review_packages import package_bytes
from review_explore import verify_discoveries
import review_context as context_policy


# Only trusted, fixed instructions may supplement a frozen packet.
RESPONSE_CORRECTION = (
    "Return one complete JSON object following the original response contract. Copy the expected "
    "identities exactly, include all required arrays and use the specified types and flags. "
    "Do not invent evidence or change the assignment.\n"
)
STATUS_CORRECTION = (
    "Correct the reviewer status error. Use exactly completed for full coverage without missing "
    "evidence, degraded for limited inspection with reviewed cells, or blocked for no reviewed "
    "cells. Partition all assigned cells and give a nonempty reason for degraded or blocked. "
    "Return the complete review.\n"
)


def content_id(value: Any) -> str:
    return "sha256:" + digest(canonical_json(value))


def read_record(store: EvidenceStore, ref: dict[str, Any]) -> dict[str, Any]:
    return normalize(store.verify_descriptor(ref))[0]


def check_primary_policy(previous: dict[str, Any], current: dict[str, Any]) -> None:
    """Retries can escalate a risk but cannot discard a required coverage check."""
    if current.get("resultKind") != "primary":
        return
    before = previous.get("expected", {})
    after = current["expected"]
    if before.get("review_profile", "deep") != after.get("review_profile", "deep"):
        raise EvidenceError("repair changed review profile")
    if profile_name(after.get("review_profile", "deep")) == "light":
        if before.get("risk") == "high" and after.get("risk") != "high":
            raise EvidenceError("repair lowered review risk")
        if current["agentName"].endswith(" Security Reviewer") and after.get("risk") != "high":
            raise EvidenceError("security review requires high risk")
    if previous.get("agentName", current["agentName"]) != current["agentName"] or any(
            before.get(k) != after.get(k) for k in ("reviewer_id", "scope_id", "skill_used", "skill_path")):
        raise EvidenceError("repair changed primary worker or scope identity")
    if previous.get("assignedCells") != current.get("assignedCells"):
        raise EvidenceError("changed coverage requires explicit replacement seats")


def stage_results(store: EvidenceStore, refs: list[dict[str, Any]], snapshot_id: str) -> dict[str, Any]:
    """Inventory every submitted job, including failures, from frozen manifests."""
    jobs: dict[str, Any] = {}
    seen_stages = set()
    sessions = {}
    run_id = None
    for ref in refs:
        manifest = read_record(store, ref)
        plan = read_record(store, manifest["plan"])
        identity = (manifest.get("runId"), manifest.get("stageId"))
        if identity in seen_stages:
            raise EvidenceError("duplicate stage manifest")
        seen_stages.add(identity)
        if (manifest.get("schema") != "review-stage-result-v1"
                or plan.get("schema") != "review-stage-v1"
                or manifest.get("snapshotId") != snapshot_id or plan.get("snapshotId") != snapshot_id
                or manifest.get("runId") != plan.get("runId") or manifest.get("stageId") != plan.get("stageId")
                or Path(plan["repoPath"]).resolve() != store.repo or Path(plan["storePath"]).resolve() != store.root):
            raise EvidenceError("stage plan/manifest identity differs")
        if run_id is not None and run_id != manifest["runId"]:
            raise EvidenceError("mixed run IDs")
        run_id = manifest["runId"]
        planned = {j["id"]: j for j in plan["jobs"]}
        returned = {j["jobId"]: j for j in manifest["jobs"]}
        if len(planned) != len(plan["jobs"]) or len(returned) != len(manifest["jobs"]) or set(planned) != set(returned):
            raise EvidenceError("stage manifest omits/duplicates planned jobs")
        for jid, job in planned.items():
            check_primary_policy(jobs[jid]["job"] if jid in jobs else job, job)
            prompt_path = Path(job["promptPath"])
            store.check_path(prompt_path)
            if not prompt_path.is_absolute() or digest(prompt_path.read_bytes()) != job["promptSha256"]:
                raise EvidenceError("stage prompt receipt mismatch")
            outcome = read_record(store, returned[jid]["result"])
            if outcome.get("jobId") != jid or outcome.get("status") != returned[jid]["status"] or len(outcome["attempts"]) != returned[jid]["attempts"]:
                raise EvidenceError("stage job outcome differs")
            attempt = outcome["attempts"][-1] if outcome["attempts"] else {}
            if "agentId" in job:
                for prior in outcome["attempts"]:
                    if "correctionPrompt" in prior:
                        prompt = store.verify_descriptor(prior["correctionPrompt"])
                        original = store.get("sha256:" + prior["promptSha256"])
                        if prompt not in (STATUS_CORRECTION.encode() + original, RESPONSE_CORRECTION.encode() + original):
                            raise EvidenceError("response correction changed the frozen assignment")
                    for field in ("stdout", "stderr", "sessionEvents", "raw", "normalized"):
                        if field in prior:
                            store.verify_descriptor(prior[field])
                    if prior["status"] == "returned":
                        session = prior.get("sessionId")
                        identity = (jid, prior["number"], prior["raw"]["id"])
                        if not session or sessions.setdefault(session, identity) != identity:
                            raise EvidenceError("worker session reused across attempts")
                if outcome["status"] == "returned" and any(attempt.get(k) != job.get(k) for k in (
                        "agentId", "agentSha256", "model", "effort", "providerSha256", "criteriaId",
                        "assignedCells", "cellInventory", "angle", "requiredIds", "snapshotBudget")):
                    raise EvidenceError("returned attempt has different CLI role, model, effort or packet")
            if outcome["status"] == "returned":
                if any(attempt.get(k) != v for k, v in {
                    "jobId": jid, "agentName": job["agentName"], "resultKind": job["resultKind"],
                    "expected": job["expected"], "promptSha256": job["promptSha256"], "status": "returned"}.items()):
                    raise EvidenceError("returned attempt belongs to another assignment")
                store.verify_descriptor(attempt["raw"])
                parsed, log = normalize(store.verify_descriptor(attempt["raw"]))
                if any(parsed.get(k) != v for k, v in job["expected"].items()):
                    raise EvidenceError("raw response differs from expected job identities")
                persisted = read_record(store, attempt["normalized"])
                log = [x.replace("remove UTF-8 BOM", "strip BOM") for x in log]
                if persisted.get("record") != parsed or persisted.get("raw_ref") != attempt["raw"] or persisted.get("transformations") != log:
                    raise EvidenceError("stage normalized result differs from original raw bytes")
            history = dict(jobs.get(jid, {}).get("raw_history", {}))
            for prior in outcome["attempts"]:
                if prior.get("resultKind") == "primary" and "expected" in prior:
                    check_primary_policy(prior, job)
                rejected_status = (prior.get("status") == "error" and prior.get("statusError") is True
                                   and prior.get("resultKind") == "primary")
                if not rejected_status and prior.get("status") != "returned":
                    continue
                if prior.get("resultKind") not in {"primary", "auxiliary"}:
                    continue
                record = read_record(store, prior["raw"])
                if (prior.get("jobId") != jid or prior["resultKind"] != job["resultKind"]
                        or prior.get("expected", {}).get("snapshot_id") != snapshot_id
                        or any(record.get(k) != v for k, v in prior["expected"].items())):
                    raise EvidenceError("historical review result identity differs")
                # Partial inspections cannot earn coverage but may still expose real defects.
                if not rejected_status or record.get("findings"):
                    history[prior["raw"]["id"]] = record
            if jid in jobs and jobs[jid]["job"]["resultKind"] != job["resultKind"]:
                raise EvidenceError("repair changed job role")
            jobs[jid] = {"job": job, "status": outcome["status"], "attempt": attempt, "raw_history": history,
                         "attempts": outcome["attempts"]}
    return jobs


def finding_errors(finding: Any) -> list[str]:
    if not isinstance(finding, dict):
        return ["finding must be an object"]
    errors = []
    for key in ("finding_id", "path", "summary", "trigger", "expected_behavior", "regression_evidence",
                "counterevidence_checked", "why_it_matters", "recommended_fix"):
        if not isinstance(finding.get(key), str) or not finding[key].strip():
            errors.append(f"finding requires nonempty {key}")
    path = finding.get("path", "")
    if not isinstance(path, str) or not path or PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts or "\\" in path or ":" in path:
        errors.append("finding path must be repository-relative POSIX path")
    if finding.get("severity") not in {"critical", "high", "medium", "low"}:
        errors.append("invalid severity")
    if finding.get("finding_kind") not in {"defect", "convention"}:
        errors.append("invalid finding_kind")
    if type(finding.get("is_blocking")) is not bool:
        errors.append("is_blocking must be a boolean")
    if finding.get("finding_kind") == "convention" and (finding.get("severity") != "low" or finding.get("is_blocking") is not False):
        errors.append("convention findings must be low and nonblocking")
    if finding.get("line_side") not in {"base", "new"}:
        errors.append("invalid line_side")
    if not (type(finding.get("line")) is int and finding["line"] > 0) and not (isinstance(finding.get("location"), str) and finding["location"].strip()):
        errors.append("finding requires a positive line or precise location")
    if finding.get("line") is not None and (type(finding["line"]) is not int or finding["line"] <= 0):
        errors.append("line must be absent/null or a positive integer")
    confidence = finding.get("confidence")
    if not ((isinstance(confidence, str) and confidence in {"low", "medium", "high"})
            or (type(confidence) in {int, float} and 0 <= confidence <= 1)):
        errors.append("invalid confidence")
    try:
        if not string_ids(finding.get("evidence_refs"), "finding evidence_refs"):
            errors.append("finding requires evidence_refs")
    except ValueError as exc:
        errors.append(str(exc))
    return errors


def auxiliary_findings(record: dict[str, Any], snapshot_id: str) -> list[dict[str, Any]]:
    if record.get("snapshot_id") != snapshot_id:
        raise EvidenceError("auxiliary snapshot differs")
    if record.get("status") not in {"matched", "mismatch", "partial", "skipped", "unavailable"} or not isinstance(record.get("checks"), list):
        raise EvidenceError("invalid auxiliary response")
    findings = record.get("code_findings", [])
    if not isinstance(findings, list) or any(not isinstance(f, dict) for f in findings):
        raise EvidenceError("auxiliary code_findings must be an array of findings")
    string_ids([f.get("finding_id") for f in findings], "auxiliary finding IDs")
    for finding in findings:
        problems = finding_errors(finding)
        if problems:
            raise EvidenceError("auxiliary finding schema: " + "; ".join(problems))
    return findings


@contextmanager
def verified_run(store, plan):
    """Serialize reconciliation with dispatch. Legacy manifests have no CLI journal."""
    refs = plan.get("stage_manifests", [])
    if not refs:
        raise EvidenceError("returned primary stage manifest is required")
    first = read_record(store, refs[0])
    if "execution" not in first and "runId" not in plan:
        yield
        return
    run_id = first["runId"]
    if (plan.get("runId", run_id) != run_id
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", run_id)):
        raise EvidenceError("invalid finalization run ID")
    run = store.root / "dispatch" / run_id
    store.check_path(run)
    lock = run / "active"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise EvidenceError("dispatch still active or unsettled") from exc
    try:
        directory = run / "stages"
        store.check_path(directory)
        stages = {p.name: p for p in directory.iterdir()}
        if len(stages) != len(refs):
            raise EvidenceError("draft omits or adds dispatched stages")
        for index, ref in enumerate(refs, 1):
            manifest = read_record(store, ref)
            stage = stages.get(manifest["stageId"])
            if stage is None or manifest.get("sequence") != index:
                raise EvidenceError("draft stage order differs from dispatch journal")
            path = stage / "manifest.json"
            store.check_path(path)
            if store.descriptor(path.read_bytes()) != ref:
                raise EvidenceError("draft stage differs from dispatch journal")
        yield
    finally:
        lock.rmdir()


def prepare(store: EvidenceStore, plan: dict[str, Any]) -> dict[str, Any]:
    with verified_run(store, plan):
        return _prepare(store, plan)


def _prepare(store: EvidenceStore, plan: dict[str, Any]) -> dict[str, Any]:
    if plan.get("schema") != "review-finalize-v1":
        raise EvidenceError("invalid finalization schema")
    if not isinstance(plan.get("limits", []), list) or any(not isinstance(x, str) or not x for x in plan.get("limits", [])):
        raise EvidenceError("limits must be a string array")
    snapshot = verify_snapshot(store, plan["snapshot"])
    changed_paths = {file["path"] for file in snapshot["files"]}
    required_gaps = plan.get("required_gaps", [])
    if not isinstance(required_gaps, list) or any(
        not isinstance(gap, dict)
        or not isinstance(gap.get("path"), str)
        or gap["path"] not in changed_paths
        or not isinstance(gap.get("reason"), str)
        or not gap["reason"].strip()
        for gap in required_gaps
    ):
        raise EvidenceError("required_gaps must list captured changed paths with nonempty reasons")
    stage_refs = plan.get("stage_manifests")
    if not isinstance(stage_refs, list) or not stage_refs:
        raise EvidenceError("returned primary stage manifest is required")
    dispatched = stage_results(store, stage_refs, snapshot["snapshot_id"])
    pp = plan["preflight"]
    if pp.get("snapshot_id") != snapshot["snapshot_id"] or pp.get("git_identities") != snapshot["git_identities"]:
        raise EvidenceError("preflight snapshot/Git identities differ")
    evidence, excerpts, access_records = {}, {}, set()
    package_cache = {}
    for ref in plan["evidence"]:
        raw = store.verify_descriptor(ref)
        if raw.startswith(b'{"arguments":') and b'"kind":"snapshot-access-v1"' in raw.partition(b"\n")[0]:
            access_records.add(ref["id"])
        if raw.startswith(b'{"declared":') or raw.startswith(b'{"kind":"review-npm-v1"'):
            if b'"kind":"review-npm-v1"' in raw.partition(b"\n")[0]:
                if raw != package_bytes(store, snapshot, load_object(raw.decode()), package_cache):
                    raise EvidenceError("npm evidence differs from pinned metadata")
        if raw.startswith(b'{"end":'):
            header = raw.partition(b"\n")[0]
            if b'"kind":"review-excerpt-v1"' in header:
                excerpts[ref["id"]] = load_object(header.decode())
        if ref["id"] in evidence:
            raise EvidenceError("duplicate evidence ID")
        evidence[ref["id"]] = ref
    if set(string_ids(pp.get("evidence_ids"), "evidence_ids")) != set(evidence):
        raise EvidenceError("preflight evidence inventory differs from verified artifacts")
    discoveries, verified_access = verify_discoveries(store, snapshot, dispatched, evidence)
    if access_records != verified_access:
        raise EvidenceError("snapshot evidence lacks a matching worker ledger")
    for assignment in pp["assignments"]:
        # Constrain all read paths before invoking the legacy read-only helper.
        for prefix in ("raw", "normalized"):
            key = prefix + "_path"
            if key not in assignment:
                continue
            path = Path(assignment[key])
            if not path.is_absolute():
                raise EvidenceError("finalization requires absolute artifact paths")
            store.check_path(path)
        criterion = assignment.get("criteria_id")
        if criterion not in evidence:
            raise EvidenceError("each assignment requires frozen criteria_id")
        execution = dispatched.get(assignment["seat_id"], {})
        job = execution.get("job", {})
        bound_fields = ("packet_id", "reviewer_id", "scope_id", "skill_used", "skill_path")
        if (job.get("resultKind") != "primary" or job.get("expected", {}).get("snapshot_id") != snapshot["snapshot_id"]
                or any(not job.get("expected", {}).get(k) or assignment.get(k) != job["expected"][k] for k in bound_fields)):
            raise EvidenceError("primary assignment differs from submitted stage job")
        if "agentId" in job and (job.get("criteriaId") != criterion or (
                "assignedCells" in job and (job["assignedCells"] != assignment["assigned_cells"]
                or job.get("angle") != assignment.get("angle")))):
            raise EvidenceError("assignment differs from frozen criteria, angle or cells")
        # Never reinterpret a frozen two-seat job as a lower-cost review.
        expected = job["expected"]
        if expected.get("review_profile", "deep") != pp.get("profile", "deep"):
            raise EvidenceError("review profile differs from submitted stage job")
        if profile_name(pp.get("profile", "deep")) == "light":
            if expected.get("risk") != assignment.get("risk"):
                raise EvidenceError("review risk differs from submitted stage job")
        if execution["status"] == "returned":
            for prefix in ("raw", "normalized"):
                ref = execution["attempt"][prefix]
                if any(assignment.get(prefix + "_" + k) != ref[k] for k in ("path", "sha256", "size")):
                    raise EvidenceError("selected primary artifacts differ from returned attempt")
    if {a["seat_id"] for a in pp["assignments"]} != {jid for jid, x in dispatched.items() if x["job"]["resultKind"] == "primary"}:
        raise EvidenceError("preflight omits/adds submitted primary jobs")
    effective_pp = {**pp, "assignments": [{**a, "execution_status": dispatched[a["seat_id"]]["status"]} for a in pp["assignments"]]}
    report = preflight(effective_pp, store.root)
    cells = {cell["cell_id"]: cell for cell in pp["required_cells"]}
    for cell in cells.values():
        seats = [a for a in pp["assignments"] if cell["cell_id"] in a["assigned_cells"] and "retired" not in a]
        needed = report["required_seats"]
        if needed > 1 and any("angle" in a for a in seats) and len(seats) >= needed:
            if len({a.get("angle") for a in seats if a.get("angle")}) < needed:
                raise EvidenceError("deep seats require distinct review angles")
    for cell in cells.values():
        refs = string_ids(cell.get("evidence_ids"), "cell evidence_ids")
        if not refs or not set(refs) <= set(evidence):
            raise EvidenceError("each cell requires accessible source evidence")
    parts = context_policy.sections(store, snapshot) if any(c.get("source_mode") for c in cells.values()) else {}
    if parts:
        context_policy.verify_ranges(parts, cells.values())
        context_policy.verify_excerpts(store, snapshot, excerpts)
    assignments = {a["seat_id"]: a for a in pp["assignments"]}
    for jid, a in assignments.items():
        job = dispatched[jid]["job"]
        if "agentId" not in job:
            continue
        if not job.get("angle") or not job.get("assignedCells"):
            raise EvidenceError("CLI review requires explicit angle and assigned cells")
        if job.get("cellInventory") != content_id([cells[cid] for cid in a["assigned_cells"]]):
            raise EvidenceError("cell paths or evidence differ from frozen assignment")
        assigned = [cells[cid] for cid in a["assigned_cells"]]
        if any(c.get("source_mode") == "scoped_diff" for c in assigned):
            context_policy.verify_packet(store, snapshot, parts, assigned, job)
        if "retired" in a and job["agentName"].endswith(" Security Reviewer"):
            for replacement in a["retired"]["replacement_seat_ids"]:
                if dispatched[replacement]["job"]["agentName"] != job["agentName"]:
                    raise EvidenceError("security reviewer replacement must retain the security role")
    # Hunk partitions were checked above. Baseline must also include every path.
    baseline_paths = {c.get("path") for c in cells.values() if c["skill_used"] == "code-review-and-quality"}
    if baseline_paths != changed_paths:
        raise EvidenceError("baseline cells must cover exactly the changed paths")
    if snapshot["files"] and not cells:
        raise EvidenceError("missing required coverage cells")
    for cell in cells.values():
        if not isinstance(cell.get("path"), str) or cell["path"] not in changed_paths:
            raise EvidenceError("required cell path is outside captured changes")
        file = next(f for f in snapshot["files"] if f["path"] == cell["path"])
        required_source = {snapshot["patch"]["id"]}
        if cell.get("source_mode") == "scoped_diff":
            if any("agentId" not in dispatched[a["seat_id"]]["job"] for a in pp["assignments"]
                   if cell["cell_id"] in a["assigned_cells"]):
                raise EvidenceError("scoped evidence requires a frozen CLI packet")
        else:
            required_source |= {file[side]["content"]["id"] for side in ("base", "new") if file[side] and "content" in file[side]}
        if not required_source <= set(cell["evidence_ids"]):
            raise EvidenceError("cell lacks frozen patch/before/after source")
    inventory: dict[tuple[str, str], dict[str, Any]] = {}
    finding_inventory = {row["raw_id"]: row["finding_ids"] for row in report["raw_finding_inventory"]}
    accepted = {}
    for result in report["records"]:
        if not result["eligible"]:
            continue
        raw_id = "sha256:" + result["raw_sha256"]
        accepted[result["seat_id"]] = raw_id
        record = result["normalized"]
        if not isinstance(record.get("evidence"), list) or record.get("missing_evidence") != []:
            raise EvidenceError("completed primary result has invalid/missing evidence arrays")
        for finding in result["normalized"]["findings"]:
            problems = finding_errors(finding)
            if problems:
                raise EvidenceError(f"raw finding schema: {'; '.join(problems)}")
            key = (raw_id, finding["finding_id"])
            inventory[key] = finding
    # A repair cannot erase any returned primary or auxiliary findings.
    # Historical results contribute claims/origins only, never coverage seats.
    for outcome in dispatched.values():
        for raw_id, record in outcome["raw_history"].items():
            if raw_id in finding_inventory:
                continue
            findings = (auxiliary_findings(record, snapshot["snapshot_id"])
                        if outcome["job"]["resultKind"] == "auxiliary" else record.get("findings"))
            if not isinstance(findings, list):
                raise EvidenceError("historical raw findings array unavailable")
            finding_inventory[raw_id] = string_ids([f.get("finding_id") for f in findings], "historical finding IDs")
            for finding in findings:
                problems = finding_errors(finding)
                if problems:
                    raise EvidenceError("historical finding schema: " + "; ".join(problems))
                inventory[(raw_id, finding["finding_id"])] = finding
    auxiliary = []
    auxiliary_raw_ids = set()
    for item in plan.get("auxiliary", []):
        if "raw" not in item:
            if item.get("status") != "skipped" or not item.get("reason"):
                raise EvidenceError("auxiliary without raw requires an explicit skipped reason")
            auxiliary.append(item)
            continue
        record = read_record(store, item["raw"])
        if item["raw"]["id"] in auxiliary_raw_ids:
            raise EvidenceError("duplicate auxiliary raw result")
        auxiliary_raw_ids.add(item["raw"]["id"])
        findings = auxiliary_findings(record, snapshot["snapshot_id"])
        # Auxiliary code findings use a separate optional array, never seats.
        if item["raw"]["id"] not in finding_inventory:
            for finding in findings:
                inventory[(item["raw"]["id"], finding["finding_id"])] = finding
            finding_inventory[item["raw"]["id"]] = [f["finding_id"] for f in findings]
        auxiliary.append(record)
    returned_auxiliary = {x["attempt"]["raw"]["id"] for x in dispatched.values()
                          if x["job"]["resultKind"] == "auxiliary" and x["status"] == "returned"}
    if returned_auxiliary != auxiliary_raw_ids:
        raise EvidenceError("auxiliary inventory omits/adds returned stage outcomes")
    for jid, outcome in dispatched.items():
        if outcome["job"]["resultKind"] == "auxiliary" and outcome["status"] != "returned":
            auxiliary.append({"status": "skipped", "reason": f"{jid}: {outcome['status']}"})
    candidates = plan.get("candidates")
    if not isinstance(candidates, list):
        raise EvidenceError("explicit candidates array required")
    candidate_ids = string_ids([c.get("candidate_id") for c in candidates], "candidate IDs")
    bundles = []
    errors = [f"必要審查未完成：{gap['path']} — {gap['reason']}" for gap in required_gaps]
    mapped: set[tuple[str, str]] = set()
    for candidate in candidates:
        cid = candidate["candidate_id"]
        if candidate.get("disposition") not in {"publish", "drop"}:
            raise EvidenceError("candidate disposition must be publish/drop; deduplicate through originals")
        if candidate["disposition"] == "drop" and not candidate.get("reason"):
            raise EvidenceError("dropped candidate requires a reason")
        originals = candidate.get("originals")
        if not isinstance(originals, list) or not originals:
            raise EvidenceError("candidate requires original raw finding pairs")
        raw_findings = []
        for original in originals:
            key = (original["raw_id"], original["finding_id"])
            if key in mapped or key not in inventory:
                raise EvidenceError("missing/ambiguous original-to-candidate mapping")
            mapped.add(key)
            raw_findings.append({"origin": original, "finding": inventory[key]})
        finding = candidate.get("finding")
        problems = finding_errors(finding)
        if problems:
            raise EvidenceError(f"{cid}: {'; '.join(problems)}")
        refs = finding["evidence_refs"]
        if not set(refs) <= set(evidence):
            raise EvidenceError("candidate references unverified evidence")
        # Full fields, originals, disposition, source bytes and snapshot bind the
        # semantic decision. Updating any of them invalidates the old decision.
        payload = {"snapshot_id": snapshot["snapshot_id"], "candidate": candidate,
                   "original_findings": raw_findings, "evidence": [evidence[x] for x in sorted(refs)]}
        bundles.append({"candidate_id": cid, "bundle_id": content_id(payload), **payload})
    if mapped != set(inventory):
        raise EvidenceError("raw findings are missing candidate dispositions")
    coverage_input = {"snapshot": plan["snapshot"], "preflight": pp,
                      "records": report["records"], "evidence": plan["evidence"]}
    if discoveries:
        coverage_input["discovered_by_seat"] = discoveries
    return {"snapshot": snapshot, "preflight": report, "cells": cells, "accepted": accepted,
            "discoveries": discoveries,
            "coverage_input_id": content_id(coverage_input), "bundles": bundles,
            "candidate_ids": candidate_ids, "auxiliary": auxiliary, "errors": errors, "dispatched": dispatched,
            "finding_inventory": [{"raw_id": raw_id, "finding_ids": ids} for raw_id, ids in finding_inventory.items()]}


def review_metrics(store, plan, dispatched, confirmed, rejected, duplicates):
    """Account for each execution once, including failures. Missing usage stays unknown."""
    fields = ("input_tokens", "output_tokens", "cached_tokens", "ai_credits", "nano_aiu")

    def totals(attempts):
        result = {}
        for field in fields:
            values = [a.get("usage", {}).get(field) for a in attempts]
            result[field] = sum(values) if values and None not in values else None
        return result

    by_worker, by_skill, attempts = {}, {}, []
    retries = 0
    for jid, row in dispatched.items():
        history = row["attempts"]
        retries += max(0, len(history) - 1)
        attempts.extend(history)
        job = row["job"]
        by_worker[jid] = dict(agent=job["agentName"], reviewer=job["expected"].get("reviewer_id"),
                              skill=job["expected"].get("skill_used"), attempts=len(history),
                              status=row["status"], estimated_tokens=job.get("estimatedTokens"),
                              token_budget=job.get("tokenBudget"), **totals(history))
        if job.get("snapshotBudget"):
            calls = [call for a in history for call in a.get("snapshotCalls", [])]
            by_worker[jid].update(snapshot_calls=len(calls),
                                  snapshot_misses=sum("evidence_id" not in call for call in calls))
        for attempt in history:
            skill = attempt.get("expected", {}).get("skill_used", job["resultKind"])
            by_skill.setdefault(skill, []).append(attempt)
    durations = [read_record(store, ref).get("duration_seconds") for ref in plan["stage_manifests"]]
    usage = totals(attempts)
    measured = usage["input_tokens"] is not None and usage["output_tokens"] is not None
    tokens = usage["input_tokens"] + usage["output_tokens"] if measured else None
    return dict(context_overflows=sum(bool(a.get("contextOverflow")) for a in attempts),
                packet_splits=plan.get("split_count", 0) + plan.get("validation_splits", 0),
                worker_usage=usage, by_worker=by_worker, by_skill={k: totals(v) for k, v in by_skill.items()},
                dispatch_seconds=sum(durations) if None not in durations else None, retries=retries,
                candidates=len(plan["candidates"]), confirmed=confirmed, rejected=rejected,
                duplicates=duplicates, worker_tokens_per_confirmed=tokens / confirmed if confirmed and measured else None)


def finalize(store: EvidenceStore, plan: dict[str, Any]) -> dict[str, Any]:
    with verified_run(store, plan):
        return _finalize(store, plan)


def _finalize(store: EvidenceStore, plan: dict[str, Any]) -> dict[str, Any]:
    ready = _prepare(store, plan)
    errors = ready["errors"]
    if not ready["preflight"]["mechanically_complete"]:
        errors.append("primary results fail mechanical completeness/quorum")
    cells = ready["cells"]
    for cell_id in ready["preflight"]["coverage_gaps"]:
        cell = cells[cell_id]
        errors.append(f"必要審查席位不足：{cell['path']} — {cell['skill_used']}（{cell_id}）")
    required = {"coverage": set(ready["preflight"]["coverage_ids"]), "claims": set(ready["candidate_ids"])}
    checked: dict[str, set[str]] = {"coverage": set(), "claims": set()}
    bundles = {b["candidate_id"]: b for b in ready["bundles"]}
    confirmed: dict[str, dict[str, Any]] = {}
    seen_jobs: set[str] = set()
    rejected = set()
    duplicates = 0
    for job in plan.get("validations", []):
        try:
            kind = job["kind"]
            if kind not in required or job["job_id"] in seen_jobs:
                raise EvidenceError("duplicate/unknown validator job")
            seen_jobs.add(job["job_id"])
            execution = ready["dispatched"].get(job["job_id"], {})
            if execution.get("job", {}).get("resultKind") != "validator" or execution.get("status") != "returned":
                raise EvidenceError("validator job is missing/failed in stage manifest")
            if execution["attempt"]["raw"] != job["raw"] or execution["job"]["expected"] != job["expected"]:
                raise EvidenceError("validator raw/expected differs from submitted job")
            ids = set(string_ids(job["required_ids"], "required_ids"))
            if not ids or not ids <= required[kind] or ids & checked[kind]:
                raise EvidenceError("foreign/duplicate validator decision IDs")
            submitted = execution["job"]
            if "requiredIds" in submitted and (submitted["requiredIds"] != job["required_ids"]
                                               or submitted["batchKind"] != kind):
                raise EvidenceError("validator required IDs differ from submitted batch")
            record = read_record(store, job["raw"])
            expected = job["expected"]
            identity_keys = {"packet_id", "snapshot_id", "scope_id", "pass_id", "batch_id", "draft_id"}
            if not identity_keys <= set(expected) or expected["snapshot_id"] != ready["snapshot"]["snapshot_id"]:
                raise EvidenceError("validator expected identities are incomplete/foreign")
            if any(record.get(k) != v for k, v in expected.items()):
                raise EvidenceError("validator returned identities differ")
            done = set(string_ids(record.get("checked_ids"), "checked_ids"))
            unresolved = set(string_ids(record.get("unresolved_ids"), "unresolved_ids"))
            if done & unresolved or done | unresolved != ids:
                raise EvidenceError("validator IDs do not partition assignment")
            raw_refs = set(string_ids(record.get("inspected_raw_ids"), "inspected_raw_ids"))
            source_refs = set(string_ids(record.get("inspected_evidence_ids"), "inspected_evidence_ids"))
            if kind == "coverage":
                if record.get("input_id") != ready["coverage_input_id"]:
                    raise EvidenceError("stale coverage input_id")
                relevant = [a for a in plan["preflight"]["assignments"] if set(a["assigned_cells"]) & ids and a["seat_id"] in ready["accepted"]]
                raw_required = {ready["accepted"][a["seat_id"]] for a in relevant}
                source_required = {ref for cid in ids for ref in cells[cid]["evidence_ids"]}
                source_required |= {a["criteria_id"] for a in relevant}
                source_required.update(key for a in relevant for key in ready["discoveries"].get(a["seat_id"], []))
                if record.get("finding_checks") != []:
                    raise EvidenceError("coverage cannot manufacture claim decisions")
            else:
                raw_required = {x["raw_id"] for cid in ids for x in bundles[cid]["candidate"]["originals"]}
                source_required = {ref for cid in ids for ref in bundles[cid]["candidate"]["finding"]["evidence_refs"]}
            if not raw_required <= raw_refs or not source_required <= source_refs:
                raise EvidenceError("validator did not inspect required raw/source artifacts")
            known_raw = {row["raw_id"] for row in ready["finding_inventory"]}
            if not raw_refs <= known_raw or not source_refs <= set(plan["preflight"]["evidence_ids"]):
                raise EvidenceError("validator inspected foreign artifacts")
            findings = record.get("finding_checks")
            if kind == "claims":
                if not isinstance(findings, list) or set(string_ids([f.get("finding_id") for f in findings], "claim IDs")) != ids:
                    raise EvidenceError("claim decision IDs differ")
                # Validate the whole response before accepting any of its claims.
                for finding in findings:
                    bundle = bundles[finding["finding_id"]]
                    if finding.get("bundle_id") != bundle["bundle_id"] or finding.get("decision") not in {"confirmed", "rejected", "unresolved"}:
                        raise EvidenceError("stale/invalid claim decision")
                    refs = set(string_ids(finding.get("evidence_refs"), "claim evidence_refs"))
                    if not refs or not refs <= source_refs or not finding.get("reason"):
                        raise EvidenceError("claim decision lacks inspected evidence/reason")
                    if finding["decision"] == "unresolved" and finding["finding_id"] not in unresolved:
                        raise EvidenceError("unresolved claim absent from unresolved_ids")
                    if finding["decision"] != "unresolved" and finding["finding_id"] not in done:
                        raise EvidenceError("resolved claim absent from checked_ids")
                    if len(bundle["candidate"]["originals"]) > 1 and finding.get("deduplication_verified") is not True:
                        raise EvidenceError("root-cause merge lacks semantic verification")
                for finding in findings:
                    cid = finding["finding_id"]
                    disposition = bundles[cid]["candidate"]["disposition"]
                    if finding["decision"] == "rejected":
                        rejected.add(cid)
                    if finding["decision"] != "unresolved":
                        duplicates += len(bundles[cid]["candidate"]["originals"]) - 1
                    if finding["decision"] == "confirmed":
                        confirmed[cid] = bundles[cid]["candidate"]["finding"]
                        if disposition != "publish":
                            errors.append(f"confirmed claim left dropped: {cid}")
                    elif finding["decision"] == "rejected" and disposition == "publish":
                        errors.append(f"published claim rejected: {cid}")
            if record.get("valid") is not True or unresolved or record.get("errors") != [] or record.get("missing_evidence") != []:
                errors.append(f"validator has unresolved gaps: {job['job_id']}")
            checked[kind] |= done
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"validator {job.get('job_id', '?')}: {exc}")
    for kind in required:
        missing = required[kind] - checked[kind]
        if missing:
            errors.append(f"missing {kind} decisions: {sorted(missing)}")
    if seen_jobs != {jid for jid, x in ready["dispatched"].items() if x["job"]["resultKind"] == "validator"}:
        errors.append("finalization omits/adds submitted validator jobs")
    try:
        if not recheck(store, ready["snapshot"]):
            errors.append("HEAD/index changed since snapshot capture; start a new run")
    except (OSError, ValueError, KeyError) as exc:
        errors.append("snapshot recheck failed: " + str(exc))
    verdict = "Incomplete" if errors else (
        "Request changes" if any(f["severity"] in {"critical", "high"} and f["is_blocking"] for f in confirmed.values()) else
        "Comment" if confirmed else "Approve")
    return {"schema": "review-final-manifest-v1", "snapshot_id": ready["snapshot"]["snapshot_id"],
            "profile": ready["preflight"]["profile"], "coverage_ids": ready["preflight"]["coverage_ids"],
            "snapshot": plan["snapshot"], "mode": ready["snapshot"]["mode"],
            "git_identities": ready["snapshot"]["git_identities"], "refs": ready["snapshot"]["refs"],
            "target_freshness": ready["snapshot"]["target_freshness"], "repo": str(store.repo),
            "input_id": content_id(plan), "coverage_input_id": ready["coverage_input_id"],
            "raw_finding_inventory": ready["finding_inventory"],
            "candidates": plan["candidates"], "verdict": verdict, "valid": not errors,
            "metrics": review_metrics(store, plan, ready["dispatched"], len(confirmed), len(rejected), duplicates),
            "confirmed_findings": [{"candidate_id": cid, **finding} for cid, finding in confirmed.items()],
            "errors": errors, "limits": plan.get("limits", []), "auxiliary": ready["auxiliary"]}


def render_report(manifest: dict[str, Any]) -> str:
    mode = "暫存區" if manifest["mode"] == "staged" else "分支"
    profile = profile_name(manifest.get("profile", "deep"))
    label = f"每個範圍初審 {SEATS[profile]} 次"
    lines = [f"# {mode}審查報告 · {label}", "", f"審查快照：`{manifest['snapshot_id']}`", "",
             f"結果：**{manifest['verdict']}**", ""]
    if profile == "light":
        lines += ["每個範圍至少需一位審查者，僅高風險或重新分派的範圍另驗覆蓋。所有候選問題均須獨立驗證。", ""]
    for key, value in manifest["git_identities"].items():
        lines.append(f"- {key}：`{value}`")
    if manifest["mode"] == "branch":
        lines.append(f"- Target freshness：{manifest['target_freshness']}")
    lines.extend(["", "## 已確認問題", ""])
    ranks = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    for finding in sorted(manifest["confirmed_findings"], key=lambda f: (ranks[f["severity"]], f["path"])):
        path = (Path(manifest["repo"]) / finding["path"]).as_posix()
        location = str(finding.get("line") or finding.get("location"))
        target = path + (":" + str(finding["line"]) if type(finding.get("line")) is int else "")
        target = target.replace("\n", "%0A").replace("\r", "%0D").replace("<", "%3C").replace(">", "%3E")
        label = finding["path"].replace("[", "\\[").replace("]", "\\]").replace("\n", " ")
        severity = "低（nit，非阻擋）" if finding["finding_kind"] == "convention" else {"critical": "嚴重", "high": "高", "medium": "中", "low": "低"}[finding["severity"]]
        lines += [f"- **{severity}：{finding['summary']}**", f"  路徑：[{label}](<{target}>)；位置：{location}（{finding['line_side']}）",
                  f"  觸發與證據：{finding['trigger']}；{', '.join(finding['evidence_refs'])}",
                  f"  預期行為：{finding['expected_behavior']}", f"  影響：{finding['why_it_matters']}",
                  f"  建議修正：{finding['recommended_fix']}", ""]
    if not manifest["confirmed_findings"]:
        lines += ["未發現已確認問題。" if manifest["valid"] else "審查未完成，目前沒有可確認的問題；此結果不代表通過。", ""]
    lines += ["## 限制與缺口", ""]
    for error in manifest["errors"]:
        lines.append("- " + error)
    for limit in manifest["limits"]:
        lines.append("- " + limit)
    if manifest["mode"] == "branch" and manifest["target_freshness"] == "unverified":
        lines.append("- Target 未 fetch，遠端新鮮度未驗證。")
    if not manifest["errors"] and not manifest["limits"]:
        lines.append("- 本報告依固定快照與已提供證據產生；未執行的測試、整合與視覺檢查不視為通過。")
    if manifest["auxiliary"]:
        lines += ["", "## Azure 描述比對", ""]
        for result in manifest["auxiliary"]:
            lines.append(f"- {result['status']}" + (f"：{result['reason']}" if result.get("reason") else ""))
            for check in result.get("checks", []):
                lines.append(f"- {check['decision']}：{check['reason']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "finalize"))
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    options = parser.parse_args(argv)
    try:
        store = EvidenceStore(options.repo, options.store)
        plan = load_object(options.plan.read_text(encoding="utf-8-sig"))
        if options.command == "prepare":
            ready = prepare(store, plan)
            payload = {"coverage_input_id": ready["coverage_input_id"], "bundles": ready["bundles"],
                       "preflight": ready["preflight"]}
            output = {"validation_inputs": store.publish(canonical_json(payload)),
                      "coverage_input_id": ready["coverage_input_id"],
                      "coverage_ids": ready["preflight"]["coverage_ids"], "claim_ids": ready["candidate_ids"],
                      "mechanically_complete": ready["preflight"]["mechanically_complete"]}
            code = 0
        else:
            manifest = finalize(store, plan)
            output = {"manifest": store.publish(canonical_json(manifest)),
                      "report": store.publish(render_report(manifest).encode("utf-8")), "verdict": manifest["verdict"]}
            code = 0 if manifest["valid"] else 1
        sys.stdout.buffer.write(canonical_json(output))
        return code
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.stdout.buffer.write(canonical_json({"verdict": "Incomplete", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
