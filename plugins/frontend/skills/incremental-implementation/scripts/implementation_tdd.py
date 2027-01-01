"""One isolated Node regression case per opted-in task. No project code runs on the host."""
import hashlib
import re
from pathlib import Path

from implementation_workers import require

# Run inside a pinned container. Ignore console output from test children.
# Validate the actual test event, never classify a nonzero process exit as Red.
REPORTER = r"""
const {run} = require('node:test');
const {isDeepStrictEqual: same} = require('node:util');
const [file, id] = process.argv.slice(2);
(async () => {
  const results = [];
  let summary;
  for await (const {type, data} of run({files: [file]})) {
    if (type === 'test:summary' && !data.file) summary = data;
    if (type === 'test:pass' || type === 'test:fail') results.push({type, data});
  }
  const counts = summary?.counts;
  if (results.length !== 1 || counts?.tests !== 1 || counts.skipped || counts.todo ||
      counts.cancelled || counts.suites) throw Error('invalid test count');
  const {type, data} = results[0];
  if (data.name !== id || data.nesting || data.skip || data.todo) throw Error('wrong test');
  if (type === 'test:pass' && summary.success && counts.passed === 1) {
    process.stdout.write('green');
    return;
  }
  const error = data.details.error;
  const cause = error?.cause;
  const oracle = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
  if (type === 'test:fail' && counts.failed === 1 && error?.failureType === 'testCodeFailure' &&
      cause?.code === 'ERR_ASSERTION' && ['strictEqual', 'deepStrictEqual'].includes(cause.operator) &&
      same(cause.expected, oracle.expected) && same(cause.actual, oracle.counterexample)) {
    process.stdout.write('red');
    return;
  }
  throw Error('wrong failure');
})().catch(() => { process.exitCode = 2; });
"""


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def configure(project):
    cases = {}
    labels = {}
    for ac in project.plan["acceptance"]:
        ac_id, key = ac["id"], ac["check"]
        rule = project.rules.get(key)
        require(isinstance(rule, dict), "missing check runner " + key)
        kind = rule.get("kind")
        labels[ac_id] = dict(check=key, level={"tdd": "behavior", "package": "package"}.get(kind, "static"))
        if kind != "tdd":
            continue
        owner = project.report["owners"][ac_id]
        task = project.tasks[owner]
        require(owner not in cases and key in project.plan["finalChecks"]
                and sum(key in t["checks"] for t in project.tasks.values()) == 1
                and sum(a["check"] == key for a in project.plan["acceptance"]) == 1,
                "TDD needs one owning task and one AC per case, plus final replay")
        require(set(rule) == {"kind", "image", "test", "expected", "counterexample", "production"}
                and rule["expected"] != rule["counterexample"], "invalid TDD oracle")
        test = rule["test"]
        require(isinstance(test, str) and test.endswith(".test.mjs") and test in task["writes"]
                and test not in project.seed_files and len(task["writes"]) > 1
                and isinstance(rule["production"], list) and set(rule["production"]) == set(task["writes"]) - {test}
                and not any(re.search(r"(^|/)(__tests__|__mocks__|fixtures?|tests?)/|[.](test|spec|config)[.]",
                                      name, re.I) for name in rule["production"])
                and not any(set(t["writes"]) & set(task["writes"]) for t in project.tasks.values()
                            if t is not task), "TDD needs an exclusive new .test.mjs and production files")
        cases[owner] = dict(case=ac_id, check=key, test=test)
    used = set(project.plan["finalChecks"]).union(*(t["checks"] for t in project.tasks.values()))
    require({k for k in used if isinstance(project.rules.get(k), dict) and project.rules[k].get("kind") == "tdd"}
            == {v["check"] for v in cases.values()}, "unmapped TDD runner")
    return cases, labels


def verify_evidence(status):
    """Bind the successful attempt to its Red baseline and all three Green revisions."""
    verified = []
    for key, case in status["tddTasks"].items():
        row, = [r for r in status["queue"] if r["task"] == key and r["phase"] == "integrated"]
        red, = [r for r in status["redEvidence"] if r["worktreeId"] == "t-" + row["token"]]
        require(red["baseSha"] == row["fork"] and all(red[k] == v for k, v in case.items()),
                "TDD baseline mismatch")
        for stage, revision in (("task", row["head"]), ("candidate", row["candidate"]),
                                ("final", status["integrationHead"])):
            require(any(e["stage"] == stage and e["sha"] == revision and e["exitCode"] == 0
                        and (stage == "final" or e["taskId"] == key)
                        and any(r.get("phase") == "green" and r["case"] == case["case"]
                                and r["id"] == case["check"] and r["exitCode"] == 0
                                and r["testSha256"] == red["testSha256"]
                                and r["runnerSha256"] == red["runnerSha256"] for r in e["results"])
                        for e in status["projectChecks"]), "missing TDD evidence at " + stage)
        verified.append(case["case"])
    return sorted(verified)


def frozen_inputs(directory, task, read):
    return {name: sha(read(directory, name)) for name in sorted(set(task["reads"]) - set(task["writes"]))}


def verify_lock(directory, case, lock, read):
    require(sha(read(directory, case["test"])) == lock["testSha256"]
            and all(sha(read(directory, name)) == digest for name, digest in lock["fixtures"].items()),
            "TDD test or fixture changed")


def runner_args(folder: Path, case):
    (folder / ".tdd.cjs").write_text(REPORTER, encoding="utf-8")
    return ["node", ".tdd.cjs", case["test"], case["case"]]
