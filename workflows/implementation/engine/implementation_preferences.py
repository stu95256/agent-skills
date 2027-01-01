"""Per-user source preferences. Only the project's external policy grants access."""
import math
import sys

from implementation_workers import ROLES, check_effort, require, role_efforts, settings, valid_model_id
from copilot import preferences
from copilot.preferences import Cancelled, ask

LABELS = dict(implementer="實作", verifier="驗收", reviewer="實作審查",
              slots="平行 Task 數", repairs="每個 Task 修復上限",
              max_concurrency="Worker 並行上限", launch_interval="啟動間隔（秒）")
FIELDS = ("slots", "repairs", "max_concurrency", "launch_interval")


def path():
    return settings.config_path().with_name("implementation.json")


def shape(value):
    require(isinstance(value, dict) and set(value) == {"models", "efforts", *FIELDS},
            "expected only implementation settings")
    preferences.validate_roles(value, ROLES)
    require(type(value["slots"]) is int and 1 <= value["slots"] <= 3, "invalid slots")
    require(type(value["repairs"]) is int and 0 <= value["repairs"] <= 3, "invalid repairs")
    count = value["max_concurrency"]
    require(count == "unlimited" or type(count) is int and count > 0, "invalid concurrency")
    delay = value["launch_interval"]
    require(type(delay) in (int, float) and delay >= 0 and math.isfinite(delay), "invalid interval")


def allowed_roles(policy):
    levels = role_efforts(policy.get("efforts", {}))
    models = policy.get("models")
    require(isinstance(models, dict) and models.keys() == ROLES.keys() and
            all(isinstance(m, str) and valid_model_id(m) for m in models.values()),
            "explicit BYOK provider/id role models required")
    result = {k: {models[k]: [levels[k]]} for k in ROLES}
    extra = policy.get("roleOptions", {})
    require(isinstance(extra, dict) and extra.keys() <= ROLES.keys(), "invalid roleOptions")
    for role, choices in extra.items():
        require(isinstance(choices, dict), "invalid roleOptions")
        for mid, efforts in choices.items():
            require(valid_model_id(mid) and isinstance(efforts, list) and efforts, "invalid model options")
            for effort in efforts:
                values = result[role].setdefault(mid, [])
                if check_effort(effort) not in values:
                    values.append(effort)
    return result


def limits(policy):
    slots = policy.get("maxSlots", 3)
    repairs = policy.get("maxRepairs")
    cap = policy.get("maxConcurrency", "unlimited")
    delay = policy.get("minLaunchInterval", 0)
    require(type(slots) is int and 1 <= slots <= 3, "invalid maxSlots")
    require(type(repairs) is int and repairs >= 0, "invalid maxRepairs")
    require(cap == "unlimited" or type(cap) is int and cap > 0, "invalid maxConcurrency")
    require(type(delay) in (int, float) and delay >= 0 and math.isfinite(delay), "invalid minLaunchInterval")
    return slots, min(3, repairs), cap, delay


def defaults(policy, args):
    slots, repairs, cap, delay = limits(policy)
    schedule = settings.resolve(args.max_concurrency, args.launch_interval)
    count = schedule["max_concurrency"]
    if args.max_concurrency is None and cap != "unlimited":
        count = cap if count == "unlimited" else min(cap, count)
    interval = schedule["launch_interval"]
    if args.launch_interval is None:
        interval = max(interval, delay)
    models = dict(policy["models"])
    for role, key in (("implementer", "model"), ("verifier", "verifier_model"), ("reviewer", "reviewer_model")):
        if getattr(args, key) is not None:
            models[role] = getattr(args, key)
    return dict(models=models, efforts=role_efforts(policy.get("efforts", {})),
                slots=min(2, slots) if args.slots is None else args.slots,
                repairs=min(1, repairs) if args.repairs is None else args.repairs,
                max_concurrency=count, launch_interval=interval)


def validate(value, policy):
    shape(value)
    roles = allowed_roles(policy)
    for role, choices in roles.items():
        require(value["efforts"][role] in choices.get(value["models"][role], []),
                f"{role} model or effort outside policy")
    slots, repairs, cap, delay = limits(policy)
    count = value["max_concurrency"]
    require(value["slots"] <= slots and value["repairs"] <= repairs and
            (cap == "unlimited" or count != "unlimited" and count <= cap) and
            value["launch_interval"] >= delay, "dispatch exceeds policy limits")


def menu(policy, default, runtime):
    previous = preferences.read(path())
    if previous is not None:
        shape(previous)
    proposal = dict(default, models={}, efforts={})
    options = {}
    conflicts = []
    for role, choices in allowed_roles(policy).items():
        available = {}
        for mid, levels in choices.items():
            if mid in runtime["efforts"]:
                supported = [v for v in levels if v == "default" or
                             runtime["supportsEffort"] and v in runtime["efforts"][mid]]
                if supported:
                    available[mid] = supported
        require(available, f"no authorized Copilot model and effort for {role}")
        options[role] = available
        prior = previous or default
        mid, effort = prior["models"][role], prior["efforts"][role]
        if effort not in available.get(mid, []):
            conflicts.append(role)
            mid = next(iter(available))
            effort = available[mid][0]
        proposal["models"][role], proposal["efforts"][role] = mid, effort
    slots, repairs, cap, delay = limits(policy)
    options.update(slots=list(range(1, slots + 1)), repairs=list(range(repairs + 1)),
                   max_concurrency=[n for n in (1, 3, 6, 9, "unlimited")
                                    if cap == "unlimited" or n != "unlimited" and n <= cap],
                   launch_interval=[n for n in (0, 10, 30, 60, 120) if n >= delay])
    if cap not in options["max_concurrency"]:
        options["max_concurrency"].append(cap)
    if delay not in options["launch_interval"]:
        options["launch_interval"].append(delay)
    for key in FIELDS:
        if previous:
            try:
                validate({**proposal, key: previous[key]}, policy)
                proposal[key] = previous[key]
            except ValueError:
                conflicts.append(key)
        for item in (default[key], proposal[key]):
            if item not in options[key]:
                options[key].append(item)
    validate(proposal, policy)
    return dict(previous=previous, proposal=proposal, options=options, conflicts=conflicts)


def save(value, repo):
    shape(value)
    target = path()
    require(not target.resolve().is_relative_to(repo), "preferences must be outside the target repository")
    preferences.write(target, value)


def display(title, value):
    print(title, file=sys.stderr)
    preferences.display_roles(value, {k: LABELS[k] for k in ROLES})
    for key in FIELDS:
        print(LABELS[key], value[key], file=sys.stderr)


def interactive(previous, proposal, options, conflicts):
    if previous:
        display("上次設定", previous)
    if conflicts:
        print("本次無法沿用", ", ".join(LABELS[k] for k in conflicts), file=sys.stderr)
    display("本次建議", proposal)
    if ask("是否修改實作設定？", ["否", "是"]) == "是":
        for role in ROLES:
            mid, effort = preferences.choose_role(LABELS[role], options[role], numbered_efforts=True)
            proposal["models"][role], proposal["efforts"][role] = mid, effort
        for key in FIELDS:
            proposal[key] = ask(LABELS[key], options[key])
    display("本次設定", proposal)
    if ask("儲存上述偏好並開始實作？", ["是", "取消"]) != "是":
        raise Cancelled
    return proposal
