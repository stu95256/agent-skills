"""Offline routing experiment. Fixtures stand in for trusted engine observations."""
from dataclasses import dataclass, replace

@dataclass(frozen=True)
class Observed:
    identity: tuple = ("orders", 3, "T2", 1, "base-a")
    exit_code: int = 0
    reports: int = 1
    changed: tuple = ("filter.ts",)
    checks: tuple = (("unit", "snapshot-b", 0),)
    snapshot: str = "snapshot-b"

def route(report, obs):
    if obs.exit_code or obs.reports != 1:
        return "execution_failed"
    if report.get("identity") != obs.identity:
        return "stale_or_wrong_task"
    if set(obs.changed) - {"filter.ts", "filter.test.ts"}:
        return "scope_violation"
    status = report.get("status")
    if status in ("NEEDS_CONTEXT", "BLOCKED"):
        if not report.get("missing"):
            return "invalid_report"
        return "resolve_evidence" if status == "NEEDS_CONTEXT" else "decision"
    if status not in ("DONE", "DONE_WITH_CONCERNS"):
        return "invalid_report"
    if report.get("snapshot") != obs.snapshot or report.get("changed") != obs.changed:
        return "reconcile_diff"
    if not obs.changed or obs.checks != (("unit", obs.snapshot, 0),):
        return "verification_required"
    return "triage" if status == "DONE_WITH_CONCERNS" else "independent_checks"

if __name__ == "__main__":
    o = Observed()
    r = dict(identity=o.identity, status="DONE", snapshot=o.snapshot, changed=o.changed)
    cases = [
        ({}, {}, "independent_checks"),
        (dict(status="DONE_WITH_CONCERNS"), {}, "triage"),
        (dict(status="NEEDS_CONTEXT", missing="API version"), {}, "resolve_evidence"),
        (dict(status="BLOCKED", missing="permission decision"), {}, "decision"),
        (dict(status="BLOCKED"), {}, "invalid_report"),
        (dict(status="APPROVED"), {}, "invalid_report"),
        ({}, dict(exit_code=1), "execution_failed"),
        ({}, dict(reports=2), "execution_failed"),
        ({}, dict(reports=0), "execution_failed"),
        ({}, dict(identity=("orders", 3, "T2", 2, "base-a")), "stale_or_wrong_task"),
        ({}, dict(identity=("orders", 4, "T2", 1, "base-a")), "stale_or_wrong_task"),
        ({}, dict(changed=("routes.ts",)), "scope_violation"),
        (dict(changed=()), {}, "reconcile_diff"),
        (dict(snapshot="old"), {}, "reconcile_diff"),
        ({}, dict(checks=()), "verification_required"),
        ({}, dict(checks=(("unit", "old", 0),)), "verification_required"),
        ({}, dict(checks=(("unit", "snapshot-b", 1),)), "verification_required"),
    ]
    for patch, state, expected in cases:
        actual = route({**r, **patch}, replace(o, **state))
        if actual != expected:
            raise AssertionError((expected, actual))
    print(len(cases), "routing cases passed")
