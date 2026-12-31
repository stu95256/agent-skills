#!/usr/bin/env python3
"""Dispatch one frozen review-stage-v1 through fresh, restricted Copilot processes."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from collections import Counter
import os
import math
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import review_acp
import review_copilot
from review_evidence import EvidenceError, EvidenceStore, canonical_json, digest
from review_finalize import auxiliary_findings, check_primary_policy, content_id, read_record
from review_preflight import IDENTITY_FIELDS, load_object, normalize, string_ids
from review_snapshot import verify_snapshot

ROLES = ("Review", "Reviewer", "Security Reviewer", "Review Validator")
KINDS = {"primary": {"primary", "auxiliary"}, "validation": {"validator"},
         "repair": {"primary", "auxiliary", "validator"}}
ARTIFACTS = ("stdout", "stderr", "sessionEvents", "raw", "normalized")


def cli_command():
    path = shutil.which("copilot")
    if os.name == "nt" and path and "copilot-shim" in path.lower():
        # The VS Code shim can shadow the standalone npm installation.
        package = Path.home() / "AppData/Roaming/npm/node_modules/@github/copilot/node_modules/@github"
        for arch in ("x64", "arm64"):
            binary = package / f"copilot-win32-{arch}/copilot.exe"
            if binary.is_file():
                path = str(binary)
                break
    if not path or "vs code" in path.lower() or "vscode" in path.lower() or Path(path).suffix.lower() in {".cmd", ".bat"}:
        raise EvidenceError("Standalone Copilot CLI required (check PATH, VS Code shims are unsupported)")
    return [str(Path(path).resolve(strict=True))]


def check_cli(command, cwd, *, require_effort=False):
    env = review_copilot._base_environment(cwd, [])
    env["COPILOT_OFFLINE"] = "true"

    def probe(flag):
        result = subprocess.run([*command, flag], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=15, check=True)
        return result.stdout.decode("utf-8").strip()
    version = probe("--version")
    flags = set(re.findall(r"--[a-z][a-z0-9-]+", probe("--help")))
    required_flags = set(review_copilot.REQUIRED_FLAGS)
    if require_effort:
        required_flags.add("--reasoning-effort")
    missing = sorted(required_flags - flags)
    if not version or missing:
        raise EvidenceError(f"Copilot CLI capability check failed, missing flags: {missing}")
    return version


def plugin_roles(plugin):
    """Only accept the project's built convention. Never resolve a role from cwd."""
    if not plugin.is_absolute():
        raise EvidenceError("use an absolute trusted --plugin-dir")
    manifest = load_object((plugin / "plugin.json").read_text(encoding="utf-8"))
    domain = {"frontend-skill": "Frontend", "backend-skill": "Backend"}.get(manifest["name"])
    if not domain:
        raise EvidenceError("unknown review plugin")
    directory = plugin / "com.github.copilot/agents"
    roles = {}
    files = list(directory.rglob("*.md"))
    for role in ROLES:
        name = domain + " " + role
        agent_id = name.lower().replace(" ", "-")
        source = directory / (agent_id + ".agent.md")
        if source.resolve(strict=True) != plugin.resolve() / source.relative_to(plugin):
            raise EvidenceError(f"unexpected agent source: {name}")
        content = source.read_text(encoding="utf-8")
        head = content.split("\n---\n", 1)[0]
        if (head.count("\nname: ") != 1 or f"name: {name}" not in head.splitlines()
                or re.search(r"^(target|agents|model|models|mcp-servers):", head, re.M)):
            raise EvidenceError(f"invalid review role: {name}")
        for other in files:
            if other == source:
                continue
            alias = other.read_text(encoding="utf-8").split("\n---\n", 1)[0]
            match = re.search(r"^name:[ \t]*(.*)$", alias, re.M)
            other_id = other.relative_to(directory).as_posix().replace("/", "--").removesuffix(".md").removesuffix(".agent")
            if other_id.casefold() == agent_id or (match and match[1].strip(" \"'").casefold() in (name.lower(), agent_id)):
                raise EvidenceError(f"ambiguous agent: {name}")
        roles[name] = (agent_id, content)
    workflow = plugin / "skills/staged-review-workflow"
    for path in ("references/skill-routing.md", "references/finding-gate.md", "templates/subagent-prompt.md",
                 "templates/validator-prompt.md", "templates/validator-claims-prompt.md",
                 "templates/validator-coverage-prompt.md", "scripts/review_packets.py",
                 "scripts/review_finalize.py", "scripts/review_snapshot.py", "scripts/review_dispatch.py",
                 "scripts/review_copilot.py", "scripts/review_acp.py", "scripts/review_preflight.py", "scripts/review_evidence.py",
                 "../branch-review-workflow/templates/subagent-prompt.md", "../code-review-and-quality/SKILL.md"):
        if not (workflow / path).is_file():
            raise EvidenceError(f"missing plugin resource: {path}")
    return domain, roles


def mount_worker(root, role, name):
    """A private agent-only plugin avoids loading other agents, skills or hooks."""
    agent_id, content = role
    plugin = root / agent_id
    if not plugin.exists():
        directory = plugin / "com.github.copilot/agents"
        directory.mkdir(parents=True)
        (plugin / "plugin.json").write_bytes(canonical_json({
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            "name": "review-worker", "version": "1.0.0", "description": name}))
        body = content.split("\n---\n", 1)[1]
        worker = f"---\nname: {name}\ndescription: {name}\ntools: []\n---\n" + body
        (directory / (agent_id + ".agent.md")).write_bytes(worker.encode())
    return plugin


MODEL_VARS = {"primary": "REVIEW_MODEL", "validator": "REVIEW_VALIDATOR_MODEL"}


EFFORT_VARS = {"primary": "REVIEW_EFFORT", "validator": "REVIEW_VALIDATOR_EFFORT"}


def requested_effort(kind, explicit=None):
    variable = EFFORT_VARS["validator" if kind == "validator" else "primary"]
    value = explicit if explicit is not None else os.getenv(variable) or "default"
    return review_copilot.check_effort(value)


def requested_model(kind, explicit=None):
    variable = MODEL_VARS["validator" if kind == "validator" else "primary"]
    value = explicit if explicit is not None else os.environ.get(variable)
    if not isinstance(value, str) or not valid_model_id(value):
        raise EvidenceError(f"provide a BYOK provider/id via {variable} or --model (see review_dispatch.py models)")
    return value


def valid_model_id(value):
    part = r"[a-zA-Z0-9][a-zA-Z0-9._:+-]*"
    return len(value) <= 256 and re.fullmatch(part + "/" + part + r"(?:/[a-zA-Z0-9._:+-]+)*", value)


def byok_choices(command=None, store=None):
    config = review_copilot.provider_path(store.boundaries if store else ())
    with worker_directory(store) as root:
        efforts = review_acp.discover(command or cli_command(), root, config, valid_model_id)
    if not efforts:
        raise EvidenceError("no selectable BYOK models. Check providers.json")
    return efforts


def model_options():
    configured = {kind: requested_model(kind) for kind, key in MODEL_VARS.items() if os.getenv(key, "").strip()}
    missing = [kind for kind in MODEL_VARS if kind not in configured]
    efforts = byok_choices()
    choices = list(efforts)
    presets = {kind: requested_effort(kind) for kind, key in EFFORT_VARS.items() if os.getenv(key)}
    for kind, model in configured.items():
        if model not in choices:
            raise EvidenceError(f"{MODEL_VARS[kind]} is not a configured BYOK model")
        review_copilot.check_effort(presets.get(kind, "default"), efforts[model])
    return dict(configured=configured, missing=missing, choices=choices if missing else [], source="byok",
                efforts=efforts, configuredEfforts=presets)


def pick_roles(catalog, labels, configured=None, presets=None):
    selected = dict(configured or {})
    missing = [role for role in labels if role not in selected]
    if missing:
        choices = list(catalog)
        menu = {str(i): mid for i, mid in enumerate(choices, 1)}
        for i, mid in menu.items():
            levels = ", ".join(catalog[mid]) or "default"
            print(f"{i}. {mid} ({levels})", file=sys.stderr)
        names = "、".join(labels[role] for role in missing)
        label = f"輸入一個編號共用，或依序輸入{names}的編號（空格分隔）" if len(missing) > 1 else f"請選擇{names}模型編號"
        while True:
            print(label + "，按 Enter 取消 > ", end="", flush=True, file=sys.stderr)
            numbers = sys.stdin.readline().split()
            if not numbers:
                raise EvidenceError("model selection cancelled")
            if len(numbers) == 1:
                numbers *= len(missing)
            if len(numbers) == len(missing) and all(n in menu for n in numbers):
                selected.update(zip(missing, (menu[n] for n in numbers)))
                break
    efforts = {}
    for role, label in labels.items():
        mid = selected[role]
        levels = catalog[mid]
        value = (presets or {}).get(role)
        if value is None and levels:
            menu = ["default", *levels]
            print(f"{label} {mid} effort（default 使用模型預設值）", file=sys.stderr)
            print("  ".join(f"{i}. {level}" for i, level in enumerate(menu, 1)), file=sys.stderr)
            while True:
                print("請輸入編號或等級，按 Enter 取消 > ", end="", flush=True, file=sys.stderr)
                answer = sys.stdin.readline().strip()
                if not answer:
                    raise EvidenceError("effort selection cancelled")
                if answer in menu:
                    value = answer
                    break
                if answer in {str(i) for i in range(1, len(menu) + 1)}:
                    value = menu[int(answer) - 1]
                    break
        efforts[role] = review_copilot.check_effort(value or "default", levels)
    return selected, efforts


def pick_models(options):
    selected, efforts = pick_roles(options["efforts"], {"primary": "初審", "validator": "驗證"},
                                   options["configured"], options["configuredEfforts"])
    return selected["primary"], selected["validator"], efforts["primary"], efforts["validator"]


@contextmanager
def worker_directory(store=None):
    # Keep transient provider secrets separate from exported evidence, even on a crash.
    parent = Path(tempfile.gettempdir()).resolve()
    if store and any(parent.is_relative_to(path) for path in [store.root, *store.boundaries]):
        raise EvidenceError("choose a private TMPDIR outside checkout, Git and evidence directories")
    for path in (parent, *parent.parents):
        if any((path / item).exists() for item in (".github/agents", ".claude/agents", ".git")):
            raise EvidenceError("worker TMPDIR must be outside projects and agent discovery roots")
    with tempfile.TemporaryDirectory(prefix="review-worker-", dir=parent) as temp:
        yield Path(temp)


def doctor(plugin, *, live=False, command=None, model=None, effort=None, cancel=None):
    domain, roles = plugin_roles(plugin)
    command = command or cli_command()
    with worker_directory() as root:
        needs_effort = live and any(requested_effort(role, effort) != "default" for role in MODEL_VARS)
        version = check_cli(command, root, require_effort=needs_effort)
        git = subprocess.check_output(["git", "--version"], cwd=root, timeout=10).decode().strip()
        result = dict(ok=True, domain=domain, copilot=version, executable=command[0],
                      agents={k: v[0] for k, v in roles.items()}, git=git, python=sys.version.split()[0],
                      provider="byok", model_access="unknown", live=live)
        if not live:
            return result
        catalog = byok_choices(command)
        probes = []
        for index, role in enumerate(("Reviewer", "Reviewer", "Security Reviewer", "Review Validator")):
            name = domain + " " + role
            nonce = uuid.uuid4().hex
            kind = "validator" if index == 3 else "primary"
            mid = requested_model(kind, model)
            level = requested_effort(kind, effort)
            provider = review_copilot.provider_identity(mid, effort=level, catalog=catalog)
            probes.append(dict(id=f"probe-{index}", agentId=roles[name][0], nonce=nonce,
                               agentSha256=digest(roles[name][1].encode()),
                               pluginDir=mount_worker(root, roles[name], name), attempts=[],
                               model=mid, effort=level, providerSha256=provider,
                               prompt="CLI role probe. Follow your agent's role probe rule. Keep nonce.\n"
                                      + canonical_json({"nonce": nonce}).decode()))
        responses = review_copilot.run_jobs(probes, plugin_dir=plugin, command=command,
                                            work_dir=root, max_retries=0, cancel=cancel)
        result["checks"] = []
        sessions = set()
        for job, response in zip(probes, responses, strict=True):
            attempt = (response["attempts"] or [{}])[-1]
            try:
                ok = response["status"] == "returned" and normalize(attempt["raw"].encode())[0] == {
                    "nonce": job["nonce"], "role_probe": job["agentId"]}
            except (KeyError, ValueError, AttributeError):
                ok = False
            session = attempt.get("sessionId")
            ok = bool(ok and session and session not in sessions)
            sessions.add(session)
            result["checks"].append(dict(sessionId=session, agent=job["agentId"], requested=job["model"], effort=job["effort"], ok=ok,
                                         actual=attempt.get("actualModel"), usage=attempt.get("usage"),
                                         error=attempt.get("error") or response.get("error")))
            result["ok"] &= ok
        result["model_access"] = "probe passed" if result["ok"] else "unverified"
        return result


def normalized_result(raw, job):
    record, log = normalize(raw)
    for key, value in job["expected"].items():
        if record.get(key) != value:
            raise EvidenceError(f"mismatched response identity: {key}")
    if job["resultKind"] == "primary":
        if record.get("status") not in ("completed", "blocked", "degraded"):
            raise EvidenceError("invalid reviewer status")
        arrays = ("findings", "reviewed_scope", "unreviewed_scope", "evidence", "missing_evidence")
    elif job["resultKind"] == "validator":
        if type(record.get("valid")) is not bool or record.get("verdict_supported") is not False:
            raise EvidenceError("invalid validator flags")
        arrays = ("checked_ids", "unresolved_ids", "inspected_raw_ids", "inspected_evidence_ids",
                  "finding_checks", "errors", "missing_evidence")
    else:
        auxiliary_findings(record, job["expected"]["snapshot_id"])
        arrays = ()
    if any(not isinstance(record.get(key), list) for key in arrays):
        raise EvidenceError("missing response arrays")
    return dict(record=record, transformations=[x.replace("remove UTF-8 BOM", "strip BOM") for x in log])


def safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", value):
        raise EvidenceError("invalid run, stage or job ID")
    return value


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise EvidenceError("missing nonempty string")
    return value


def freeze_jobs(store, plan, roles, model, effort=None, *, command=None):
    if plan.get("schema") != "review-stage-v1" or plan.get("kind") not in KINDS:
        raise EvidenceError("invalid stage plan")
    safe_id(plan["runId"])
    safe_id(plan["stageId"])
    if not isinstance(plan.get("jobs"), list) or not plan["jobs"]:
        raise EvidenceError("expected a nonempty jobs array")
    if not isinstance(plan.get("snapshot"), dict):
        raise EvidenceError("stage requires a frozen snapshot descriptor")
    snapshot = verify_snapshot(store, plan["snapshot"])
    if not snapshot["files"] or snapshot["snapshot_id"] != plan["snapshotId"]:
        raise EvidenceError("captured snapshot differs")
    if any(not isinstance(j, dict) or not {"id", "description", "resultKind", "agentName",
            "expected", "promptPath", "promptSha256"} <= j.keys() for j in plan["jobs"]):
        raise EvidenceError("missing required job fields")
    string_ids([safe_id(j["id"]).lower() for j in plan["jobs"]], "jobs")
    packets, reviewers, batches, frozen = [], [], [], []
    angles = {}
    catalog = None
    for job in plan["jobs"]:
        kind, name, expected = job["resultKind"], job["agentName"], job["expected"]
        required(job["description"])
        if (kind not in KINDS[plan["kind"]] or name not in roles or name.endswith(" Review")
                or name.endswith(" Review Validator") != (kind == "validator")
                or (kind == "auxiliary" and name.endswith(" Security Reviewer"))):
            raise EvidenceError("worker role does not match stage/domain")
        if not isinstance(expected, dict) or expected.get("snapshot_id") != plan["snapshotId"]:
            raise EvidenceError("job snapshot differs from stage")
        for key in ("packet_id", "snapshot_id", "scope_id"):
            required(expected.get(key))
        for value in expected.values():
            required(value)
        packets.append(expected["packet_id"])
        if kind == "primary":
            for key in IDENTITY_FIELDS:
                required(expected.get(key))
            reviewers.append(expected["reviewer_id"])
            check_primary_policy(job, job)
            profile = expected.get("review_profile", "deep")
            if profile not in ("deep", "light", "輕量") or (
                    profile != "deep" and expected.get("risk") not in ("routine", "high")):
                raise EvidenceError("invalid profile or risk")
            if not string_ids(job.get("assignedCells"), "assignedCells"):
                raise EvidenceError("empty primary scope")
            angle = required(job.get("angle"))
            if profile == "deep":
                for cell in job["assignedCells"]:
                    group = angles.setdefault(cell, set())
                    if angle in group:
                        raise EvidenceError("Deep requires distinct angles per cell")
                    group.add(angle)
            store.get(required(job.get("criteriaId")))
        elif kind == "validator":
            for key in ("batch_id", "pass_id", "draft_id"):
                required(expected.get(key))
            if (job.get("batchKind") not in ("claims", "coverage")
                    or not string_ids(job.get("requiredIds"), "requiredIds")):
                raise EvidenceError("validator requires batch kind and decision IDs")
            if job["batchKind"] == "coverage":
                required(expected.get("input_id"))
            batches.append(expected["batch_id"])
        path = Path(job["promptPath"])
        store.check_path(path)
        data = path.read_bytes()
        if not path.is_absolute() or not data.strip() or digest(data) != job["promptSha256"]:
            raise EvidenceError("invalid prompt path or hash")
        if kind != "auxiliary":
            packet = load_object(data.decode("utf-8").strip().split("\n")[-1])
            if packet.get("expected") != expected:
                raise EvidenceError("prompt differs from expected identities")
            if kind == "primary":
                cells = packet["cells"]
                if (job.get("cellInventory") != content_id(cells)
                        or job["assignedCells"] != [c["cell_id"] for c in cells]
                        or any(c["skill_used"] != expected["skill_used"] for c in cells)
                        or packet.get("angle") != angle or packet.get("criteria_id") != job["criteriaId"]
                        or packet["criteria"].encode() != store.get(job["criteriaId"])):
                    raise EvidenceError("prompt differs from primary scope, angle or criteria")
            elif packet["required_ids"] != job["requiredIds"] or packet["batch_kind"] != job["batchKind"]:
                raise EvidenceError("prompt differs from validation batch")
        agent_id, content = roles[name]
        selected = requested_model(kind, model or job.get("model", plan.get("model")))
        level = requested_effort(kind, effort if effort is not None else job.get("effort", plan.get("effort")))
        if catalog is None:
            catalog = byok_choices(command, store)
        provider = review_copilot.provider_identity(selected, store.boundaries, effort=level, catalog=catalog)
        frozen.append({**job, "providerSha256": provider, "agentId": agent_id, "agentSha256": digest(content.encode()),
                       "model": selected, "effort": level, "promptPath": store.publish(data)["path"]})
    if plan["kind"] == "primary" and any(len(group) < 2 for group in angles.values()):
        raise EvidenceError("missing required Deep reviewer")
    for ids, label in ((packets, "packets"), (reviewers, "reviewers"), (batches, "batches")):
        string_ids(ids, label)
    return frozen


def bind(store, path, value):
    """Write once, including across dispatchers. Never overwrite an unfinished run."""
    store.check_path(path)
    ref = store.publish(canonical_json(value))
    try:
        os.link(ref["path"], path)
    except FileExistsError:
        if path.read_bytes() != canonical_json(value):
            raise EvidenceError(f"conflicting immutable run record: {path.name}")
    return ref


def assignment(job):
    return {"jobId": job["id"], **{key: job[key] for key in (
        "agentId", "agentName", "agentSha256", "resultKind", "expected", "model", "effort",
        "promptSha256", "providerSha256", "criteriaId", "cellInventory", "assignedCells", "requiredIds", "angle") if key in job}}


def past_attempts(store, run, job):
    directory = run / "jobs" / job["id"]
    store.check_path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    attempts = []
    starts = list(directory.glob("*.start"))
    if len(starts) != len(list(directory.glob("*.result"))):
        raise EvidenceError("unsettled attempt, refuse redispatch")
    for n in range(1, len(starts) + 1):
        start = directory / f"{n}.start"
        result = directory / f"{n}.result"
        store.check_path(start)
        store.check_path(result)
        entry = load_object(start.read_text(encoding="utf-8"))
        ref = load_object(result.read_text(encoding="utf-8"))
        attempt = read_record(store, ref)
        if (entry["jobId"] != job["id"] or entry["number"] != n or attempt["status"] == "unknown"
                or any(attempt.get(k) != v for k, v in entry.items())
                or attempt["resultKind"] != job["resultKind"]):
            raise EvidenceError("unsettled or inconsistent prior attempt")
        check_primary_policy(attempt, job)
        for key in ARTIFACTS:
            if key in attempt:
                store.verify_descriptor(attempt[key])
        attempts.append(attempt)
    return attempts


def run_stage(plugin, plan_path, *, command=None, model=None, effort=None, max_concurrency=2,
              timeout=600, max_retries=2, launch_interval=0, cancel=None):
    if (type(max_concurrency) is not int or max_concurrency < 1 or type(max_retries) is not int
            or max_retries < 0 or not math.isfinite(timeout) or timeout <= 0
            or not math.isfinite(launch_interval) or launch_interval < 0):
        raise EvidenceError("invalid scheduling limits")
    _, roles = plugin_roles(plugin)
    plan = load_object(plan_path.read_text(encoding="utf-8-sig"))
    repo, root = Path(plan["repoPath"]), Path(plan["storePath"])
    if not all(p.is_absolute() for p in (repo, root, plan_path)):
        raise EvidenceError("plan, repository and store must be absolute")
    store = EvidenceStore(repo, root)
    store.check_path(plan_path)
    if repo.resolve() != store.repo or any(plugin.resolve().is_relative_to(p) for p in store.boundaries):
        raise EvidenceError("use the verified checkout root and a trusted plugin outside it")
    if os.name == "posix" and (store.root.stat().st_mode & 0o077 or store.root.stat().st_uid != os.getuid()):
        raise EvidenceError("use an owner-only private evidence store (mktemp -d)")
    if plan.get("kind") == "repair" and isinstance(plan.get("jobs"), list):
        for job in plan["jobs"]:
            selected = model or job.get("model") or plan.get("model")
            inherit_effort = effort is None and "effort" not in plan and "effort" not in job
            if not selected or inherit_effort:
                previous = past_attempts(store, store.root / "dispatch" / safe_id(plan["runId"]),
                                         {**job, "id": safe_id(job["id"])})
                if previous and (not selected or selected == previous[-1]["model"]):
                    job["model"] = previous[-1]["model"]
                    if inherit_effort:
                        job["effort"] = previous[-1].get("effort", "default")
    command = command or cli_command()
    plan["jobs"] = freeze_jobs(store, plan, roles, model, effort, command=command)
    run = store.root / "dispatch" / plan["runId"]
    store.check_path(run)
    run.mkdir(parents=True, exist_ok=True)
    bind(store, run / "identity.json", dict(schema="review-run-v1", runId=plan["runId"],
                                           snapshotId=plan["snapshotId"], snapshot=plan["snapshot"], repo=str(store.repo),
                                           maxRetries=max_retries, plugin=str(plugin.resolve())))
    lock = run / "active"
    lock.mkdir()
    keep_lock = False
    stage = run / "stages" / plan["stageId"]
    try:
        store.check_path(stage)
        if stage.exists():
            raise EvidenceError("stage already reserved, inspect the existing manifest")
        with worker_directory(store) as work:
            needs_effort = any(job["effort"] != "default" for job in plan["jobs"])
            version = check_cli(command, work, require_effort=needs_effort)
            jobs, rows = [], {}
            for job in plan["jobs"]:
                attempts = past_attempts(store, run, job)
                if attempts and attempts[-1]["status"] == "returned" and all(
                        attempts[-1].get(k) == v for k, v in assignment(job).items()):
                    rows[job["id"]] = dict(jobId=job["id"], status="returned", reused=True, attempts=attempts)
                else:
                    jobs.append({**job, "prompt": store.get("sha256:" + job["promptSha256"]).decode(),
                                 "pluginDir": mount_worker(work, roles[job["agentName"]], job["agentName"]),
                                 "attempts": attempts})

            def journal_path(job, n, suffix):
                return run / "jobs" / job["id"] / f"{n}.{suffix}"

            def start(job, n):
                bind(store, journal_path(job, n, "start"),
                     dict(**assignment(job), stageId=plan["stageId"], number=n))

            def finish(job, attempt):
                attempt.update(**assignment(job), stageId=plan["stageId"])
                for key in ("stdout", "stderr", "sessionEvents"):
                    if key in attempt:
                        attempt[key] = store.publish(attempt[key])
                raw = attempt.pop("raw", None)
                if raw is not None:
                    attempt["raw"] = store.publish(raw.encode())
                if attempt["status"] == "returned":
                    try:
                        if not raw:
                            raise EvidenceError("empty CLI response")
                        parsed = normalized_result(raw.encode(), job)
                        parsed["raw_ref"] = attempt["raw"]
                        attempt["normalized"] = store.publish(canonical_json(parsed))
                    except (ValueError, KeyError, TypeError, RecursionError) as exc:
                        attempt.update(status="error", error=str(exc))
                ref = store.publish(canonical_json(attempt))
                bind(store, journal_path(job, attempt["number"], "result"), ref)

            sequence = 1 + len(list((run / "stages").iterdir())) if (run / "stages").exists() else 1
            stage.mkdir(parents=True)
            plan_ref = store.publish(canonical_json(plan))
            execution = dict(copilot=version, maxRetries=max_retries, maxConcurrency=max_concurrency,
                             timeout=timeout, launchInterval=launch_interval)
            bind(store, stage / "stage.json", dict(plan=plan_ref, execution=execution))
            started = time.monotonic()
            keep_lock = True
            try:
                if jobs:
                    results = review_copilot.run_jobs(jobs, plugin_dir=plugin, command=command, work_dir=work,
                                max_concurrency=max_concurrency, timeout=timeout, max_retries=max_retries,
                                launch_interval=launch_interval, cancel=cancel, on_start=start, on_finish=finish)
                    rows.update((row["jobId"], row) for row in results)
            except BaseException as exc:
                bind(store, stage / "interruption.json", {"status": "unknown", "error": str(exc)})
                raise
            counts = Counter(row["status"] for row in rows.values())
            state = "interrupted" if counts["unknown"] or counts["cancelled"] else "settled"
            inventory = []
            for job in plan["jobs"]:
                row = rows[job["id"]]
                inventory.append(dict(jobId=job["id"], status=row["status"], attempts=len(row["attempts"]),
                                      result=store.publish(canonical_json(row))))
            manifest = dict(schema="review-stage-result-v1", sequence=sequence, kind=plan["kind"], runId=plan["runId"],
                            stageId=plan["stageId"], snapshotId=plan["snapshotId"], state=state,
                            plan=plan_ref, execution=execution, jobs=inventory,
                            duration_seconds=time.monotonic() - started,
                            counts={k: counts[k] for k in ("returned", "failed", "unknown", "cancelled")})
            ref = bind(store, stage / "manifest.json", manifest)
            keep_lock = bool(counts["unknown"])
            reply = dict(runId=plan["runId"], stageId=plan["stageId"], state=state, manifest=ref)
            if any(rows[job["id"]]["status"] != "returned" and job["resultKind"] != "auxiliary"
                   for job in plan["jobs"]):
                reply["verdict"] = "Incomplete"
            return reply
    finally:
        if not keep_lock:
            lock.rmdir()


def cancellation():
    event = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: event.set())
    return event


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    models = commands.add_parser("models", help="list choices for missing review model settings")
    models.add_argument("--pick", action="store_true", help="print primary and validator IDs followed by their efforts")
    check = commands.add_parser("doctor")
    check.add_argument("--live", action="store_true", help="spend quota on four isolated synthetic probes")
    run = commands.add_parser("run-stage")
    run.add_argument("--plan", type=Path, required=True)
    run.add_argument("--max-concurrency", type=int, default=2)
    run.add_argument("--timeout", type=float, default=600)
    run.add_argument("--launch-interval", type=float, default=0)
    run.add_argument("--max-retries", type=int, default=2)
    for sub in (check, run):
        sub.add_argument("--plugin-dir", type=Path, required=True)
        sub.add_argument("--model")
        sub.add_argument("--effort", "--reasoning-effort", help="default or a level offered by Copilot ACP")
    args = vars(parser.parse_args(argv))
    action = args.pop("action")
    try:
        if action == "models":
            if args["pick"] and not sys.stdin.isatty():
                raise EvidenceError("--pick requires an interactive terminal. Use models for JSON")
            options = model_options()
            if args["pick"]:
                print(*pick_models(options), sep="\t")
            else:
                sys.stdout.buffer.write(canonical_json(options))
            return 0
        plugin = args.pop("plugin_dir")
        cancel = cancellation()
        if action == "doctor":
            result = doctor(plugin, cancel=cancel, **args)
            if not result["ok"]:
                result["verdict"] = "Incomplete"
        else:
            result = run_stage(plugin, args.pop("plan"), cancel=cancel, **args)
        sys.stdout.buffer.write(canonical_json(result))
        return 1 if result.get("verdict") == "Incomplete" else 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, subprocess.SubprocessError) as exc:
        output = sys.stderr if action == "models" and args["pick"] else sys.stdout
        output.buffer.write(canonical_json({"verdict": "Incomplete", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
