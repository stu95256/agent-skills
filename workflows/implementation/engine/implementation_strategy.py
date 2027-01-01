"""Recommend focused checks. Execution is strictly limited to explicit policy runners."""
import hashlib
import json
from pathlib import Path
import re

from implementation_workers import Repair, require
from copilot.codec import load_object

PROBES = {"property", "browser", "visual"}
SCRIPT = Path(__file__).with_name("implementation_probe.cjs")


def strategies(project):
    by_task = {}
    api_paths = {item["path"] for item in project.patterns["apiCandidates"]}
    for key, task in project.tasks.items():
        checks = {c: project.rules[c]["kind"] for c in task["checks"]}
        goal = " ".join([task["goal"], *task["writes"],
                         *(a["expected"] for a in project.plan["acceptance"] if a["id"] in task["owns"])])
        hints = []
        for name, pattern in (
                ("regression", r"\b(bug|regression|fix)\b|修復|修正|回歸"),
                ("contract", r"\b(api|client|query|request|dto|fetch)\b|串接|請求"),
                ("property", r"serializ|round.?trip|normaliz|idempoten|序列化|可逆|正規化|冪等"),
                ("browser", r"focus|navigation|keyboard|submit|焦點|鍵盤|導覽|送出"),
                ("visual", r"responsive|layout|figma|\.s?css\b|版面|排版|響應式")):
            if re.search(pattern, goal, re.I) or (name == "contract" and api_paths.intersection(task["writes"])):
                hints.append(name)
        configured = set(checks.values())
        for probe in sorted(configured & PROBES):
            if probe not in hints:
                hints.append(probe)
        by_task[key] = dict(recommended=hints or ["project"], checks=checks,
                            staticOnly=configured <= {"syntax", "contains"})
    return by_task


def configure(project):
    targets = {}
    all_checks = set(project.plan["finalChecks"]).union(*(t["checks"] for t in project.tasks.values()))
    for key in sorted(all_checks):
        rule = project.rules.get(key)
        require(isinstance(rule, dict), "missing check runner " + key)
        require(isinstance(rule.get("kind"), str), "missing check kind")
        if rule["kind"] not in PROBES:
            continue
        cases = [a["id"] for a in project.plan["acceptance"] if a["check"] == key]
        owners = [t for t in project.tasks.values() if key in t["checks"]]
        require(len(cases) == len(owners) == 1 and cases[0] in owners[0]["owns"]
                and key in project.plan["finalChecks"], "probe requires one AC, one owner and final replay")
        task = owners[0]
        available = set(task["reads"] + task["writes"])
        files = rule.get("files")
        require(isinstance(files, list) and all(isinstance(p, str) for p in files)
                and len(files) == len(set(files)) and set(files) <= available
                and set(files).intersection(task["writes"]) and rule.get("entry") in files,
                "probe must exercise scoped files")
        validate(rule)
        if rule["kind"] == "property":
            require(rule["entry"] in task["writes"], "property entry must be a task write")
        digest = hashlib.sha256(SCRIPT.read_bytes() + json.dumps(rule, sort_keys=True).encode()).hexdigest()
        targets[key] = dict(case=cases[0], task=task["id"], kind=rule["kind"],
                            runnerSha256=digest, expectedObservation=expected_observation(rule))
        project.coverage[cases[0]]["level"] = rule["kind"]
    return targets


def validate(rule):
    common = {"kind", "image", "entry", "files"}
    if rule["kind"] == "property":
        fields = common | {"domain", "transform", "seed", "runs"}
        require(set(rule) in (fields, fields | {"inverse"}) and rule["domain"] in ("integer", "string")
                and rule["entry"].endswith((".mjs", ".js"))
                and all(isinstance(rule[k], str) and re.fullmatch(r"[a-zA-Z_$][\w$]*", rule[k])
                        for k in ("transform", "inverse") if k in rule)
                and type(rule["seed"]) is int and -(2**31) <= rule["seed"] < 2**31
                and type(rule["runs"]) is int and 10 <= rule["runs"] <= 1000, "invalid property rule")
        return
    expected = common | {"viewport", "steps"}
    if rule["kind"] == "visual":
        expected.add("baselineSha256")
        require(isinstance(rule.get("baselineSha256"), str) and
                re.fullmatch("[a-f0-9]{64}", rule["baselineSha256"]), "approved screenshot digest required")
    viewport = rule.get("viewport")
    steps = rule.get("steps")
    require(set(rule) == expected and rule["entry"].endswith(".html")
            and isinstance(viewport, dict) and set(viewport) == {"width", "height"}
            and all(type(v) is int and 100 <= v <= 4096 for v in viewport.values())
            and isinstance(steps, list) and 1 <= len(steps) <= 24, "invalid browser rule")
    for step in steps:
        require(isinstance(step, dict) and step.get("action") in ("click", "fill", "press", "visible", "text", "focused")
                and isinstance(step.get("selector"), str) and 0 < len(step["selector"]) <= 256,
                "invalid browser step")
        fields = {"action", "selector"}
        if step["action"] in ("text", "press", "fill"):
            fields.add("value")
            require(isinstance(step.get("value"), str) and len(step["value"]) <= 2048, "invalid browser value")
        require(set(step) == fields, "unexpected browser step field")
    require(steps[-1]["action"] in ("visible", "text", "focused"), "end with a browser assertion")


def expected_observation(rule):
    if rule["kind"] == "property":
        return dict(kind="property", passed=True, runs=rule["runs"], seed=rule["seed"], replay="")
    count = sum(s["action"] in ("text", "visible", "focused") for s in rule["steps"])
    expected = dict(kind=rule["kind"], passed=True, assertions=count)
    if rule["kind"] == "visual":
        expected["screenshotSha256"] = rule["baselineSha256"]
    return expected


def matches(observation, expected):
    return observation == expected and all(type(observation[k]) is type(v) for k, v in expected.items())


def report(rule, data):
    require(len(data) <= 4096, "oversized probe result")
    result = load_object(data.decode())
    require(result.get("kind") == rule["kind"] and type(result.get("passed")) is bool,
            "invalid probe result")
    if not result["passed"]:
        replay = ""
        if rule["kind"] == "property" and re.fullmatch(r"[0-9:]{1,150}", str(result.get("replay"))):
            replay = f' seed={rule["seed"]} path={result["replay"]}'
        raise Repair(rule["kind"] + " assertion failed" + replay)
    require(matches(result, expected_observation(rule)), "probe evidence mismatch")
    return result


def verify_probes(status):
    verified = []
    for key, spec in status["probes"].items():
        row, = [r for r in status["queue"] if r["task"] == spec["task"] and r["phase"] == "integrated"]
        for stage, sha in (("task", row["head"]), ("candidate", row["candidate"]),
                           ("final", status["integrationHead"])):
            require(any(e["stage"] == stage and e["sha"] == sha and e["exitCode"] == 0
                        and (stage == "final" or e["taskId"] == spec["task"])
                        and any(r["id"] == key and r["exitCode"] == 0
                                and all(r.get(k) == v for k, v in spec.items())
                                and matches(r.get("observation"), spec["expectedObservation"])
                                for r in e["results"])
                        for e in status["projectChecks"]), "missing probe evidence at " + stage)
        verified.append(spec["case"])
    return verified
