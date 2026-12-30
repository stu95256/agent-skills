"""Built-in, data-only orders project. All executable sources are fixed locally."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading

from implementation_workers import require, load_object, Repair

SOURCE = Path(__file__).parent / "fixtures/orders"
SEED = ("index.html", "orders.mjs", "check.mjs", "data.json")
# File stem, dependencies, contract, negative acceptance case.
TASKS = {
    "T1": ("query", [], 'Use collection "items" and field "status" for the existing API.', "Wrong response key"),
    "T2": ("filters", ["query"], 'Use initial "paid" and all "*" for the status selector.', "Reset keeps a filter"),
    "T3": ("table", ["query"], 'Use empty "查無訂單" for zero matches.', "Previous rows remain"),
    "T4": ("page", ["filters", "table"], 'Use action "reset" and label "清除篩選" for the button.', "Button does nothing"),
}
SAMPLE = {"T1": dict(collection="items", field="status"), "T2": dict(initial="paid", all="*"),
          "T3": dict(empty="查無訂單"), "T4": dict(action="reset", label="清除篩選")}


def encoded(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


class Orders:
    def __init__(self, workers, preview, repairs):
        self.workers = workers
        self.cancel = workers.cancel if workers else threading.Event()
        self.mode = "orders-copilot" if workers else "orders-offline"
        self.preview = preview
        self.repairs = repairs
        self.node = shutil.which("node")
        require(self.node, "orders lab needs Node.js 18+")
        self.env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "LANG") if k in os.environ}
        version = subprocess.check_output([self.node, "--version"], env=self.env, timeout=10)
        require(int(version.lstrip(b"v").split(b".")[0]) >= 18, "Node.js 18+ required")
        self.feedback = {}
        self.inputs = {}

    def seed(self, repo):
        for name in SEED:
            (repo / name).write_bytes((SOURCE / name).read_bytes())

    def bind(self, root, base, slots):
        plan = dict(schemaVersion=2, planId="orders-lab", revision=1, baseSha=base,
                    design=dict(designId="orders-filter", revision=1,
                                digest=hashlib.sha256(encoded(TASKS)).hexdigest()),
                    baseline=["orders.v2"], scope=[], acceptance=[], tasks=[], finalChecks=["integration"])
        for key, (stem, reads, goal, negative) in TASKS.items():
            name = stem + ".json"
            ac = "AC" + key[1:]
            plan["scope"].append(name)
            plan["acceptance"].append(dict(id=ac, source="D1", expected=goal,
                                           counterexample=negative, check=ac))
            plan["tasks"].append(dict(id=key, goal=goal, sources=["D1"], owns=[ac], contributesTo=[],
                                      after=[], requires=[r + ".v1" for r in reads] or ["orders.v2"],
                                      provides=[stem + ".v1"], reads=[r + ".json" for r in reads],
                                      writes=[name], resources=[], checks=[ac], constraints=["Flat JSON strings only"]))
        self.report = self.preview(plan, slots)
        self.digest = hashlib.sha256(encoded(plan)).hexdigest()
        (root / "plan.json").write_bytes(encoded(plan))
        self.tasks = {t["id"]: t for t in plan["tasks"]}
        return self.digest, self.report

    def ask(self, role, context, content=""):
        key = context["taskId"]
        if key == "final":
            goal = "Check all four configs together against the requirements and project code."
            task = {k: t["goal"] for k, t in self.tasks.items()}
        else:
            task = self.tasks[key]
            goal = task["goal"] + " Return only the specified keys in a flat JSON object."
        if self.workers:
            meta = dict(task=task, inputs=self.inputs.get(key, {}), goal=goal,
                        code=(SOURCE / "orders.mjs").read_text(encoding="utf8"))
            if role == "implementer" and key in self.feedback:
                meta["repair"] = self.feedback[key]
            return self.workers.ask(role, context, content, project=meta)
        value = encoded(SAMPLE[key]).decode() if role == "implementer" else "PASS"
        return value, json.dumps(dict(role=role, context=context, simulation=True))

    def prepare(self, key, directory):
        self.inputs[key] = {name: json.loads((directory / name).read_bytes())
                            for name in self.tasks[key]["reads"]}

    def normalize(self, key, value):
        try:
            obj = load_object(value)
            if obj.keys() != SAMPLE[key].keys() or any(
                    not isinstance(v, str) or len(v) > 64 for v in obj.values()):
                raise ValueError
            return encoded(obj).decode()
        except (ValueError, RecursionError):
            raise Repair("expected string fields " + ", ".join(SAMPLE[key])) from None

    def test(self, directory, required):
        for name in SEED:
            source = directory / name
            require(not source.is_symlink() and source.read_bytes() == (SOURCE / name).read_bytes(),
                    "project baseline changed")
        result = subprocess.run([self.node, str(SOURCE.resolve() / "check.mjs"), *required],
                                cwd=directory, env=self.env, capture_output=True, timeout=15)
        if result.returncode:
            if b"AssertionError" in result.stderr:
                raise Repair("orders acceptance failed for " + ", ".join(required))
            raise RuntimeError("orders test runner failed")

    def final(self, directory, sha):
        self.test(directory, [t[0] for t in TASKS.values()])
        files = {name: json.loads((directory / name).read_bytes())
                 for name in (t[0] + ".json" for t in TASKS.values())}
        _, proof = self.ask("reviewer", dict(taskId="final", planHash=self.digest, taskHead=sha),
                            encoded(files).decode())
        return proof
