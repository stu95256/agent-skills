"""Interactive review defaults shared by the coordinator and terminal."""
import json
import os
from pathlib import Path
import sys
import tempfile

from review_copilot import byok_choices
from copilot import settings
from copilot.models import valid_model_id
from copilot.provider import check_effort

from review_preflight import SEATS

PROFILES = (*SEATS, "quick")
COUNTS = (0, 3, 6, 9)
INTERVALS = (0, 10, 30, 60, 120)
ROLES = {"primary": "初審", "validator": "驗證"}


def path():
    return settings.config_path().with_name("review.json")


def last(model_vars, effort_vars):
    try:
        previous = json.loads(path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        limits = settings.resolve()
        count = limits["max_concurrency"]
        seconds = limits["launch_interval"]
        previous = dict(profile="deep",
                        models={k: os.getenv(v) or None for k, v in model_vars.items()},
                        efforts={k: os.getenv(v) or "default" for k, v in effort_vars.items()},
                        max_concurrency=count if count in COUNTS else 0 if count == "unlimited" else 6,
                        launch_interval=int(seconds) if seconds in INTERVALS else 10)
        return dict(saved=False, previous=previous)
    return dict(saved=True, previous=previous)


def validate(value, catalog):
    if value["profile"] not in PROFILES:
        raise ValueError("invalid review profile")
    for key, choices in (("max_concurrency", COUNTS), ("launch_interval", INTERVALS)):
        if type(value[key]) is not int or value[key] not in choices:
            raise ValueError(f"invalid {key}")
    if set(value) != {"profile", "models", "efforts", "max_concurrency", "launch_interval"}:
        raise ValueError("unexpected review settings")
    if set(value["models"]) != ROLES.keys() or set(value["efforts"]) != ROLES.keys():
        raise ValueError("invalid review roles")
    for role, mid in value["models"].items():
        if not isinstance(mid, str) or not valid_model_id(mid) or mid not in catalog:
            raise ValueError(f"choose a current Copilot model for {role}")
        effort = check_effort(value["efforts"][role], catalog[mid])
        if catalog[mid] and effort not in catalog[mid]:
            raise ValueError(f"choose a current Copilot effort for {role}")


def save(value, previous, catalog=None):
    if value["profile"] == "quick":
        value = dict(previous, profile="quick")
    else:
        validate(value, byok_choices() if catalog is None else catalog)
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return value


def ask(label, menu):
    print(label, " / ".join(f"{k} ({v})" if k != str(v) else k for k, v in menu.items()), file=sys.stderr)
    while True:
        print("請選擇，Enter 取消 > ", end="", flush=True, file=sys.stderr)
        answer = sys.stdin.readline().strip()
        if not answer:
            raise ValueError("review selection cancelled")
        if answer in menu:
            return menu[answer]


def interactive(saved, previous):
    print("上次設定" if saved else "首次預設", f'{SEATS[previous["profile"]]} 次' if previous["profile"] in SEATS else "單人快看", file=sys.stderr)
    for role, label in ROLES.items():
        print(label, previous["models"][role] or "未設定", previous["efforts"][role], file=sys.stderr)
    print("並行數", previous["max_concurrency"] or "0 (不限制)",
          "間隔", str(previous["launch_interval"]) + "s", file=sys.stderr)
    editing = ask("是否修改？", {"y": "是", "n": "否"}) == "是"
    profile = previous["profile"]
    if editing:
        answer = ask("每個範圍初審幾次？(q 單人快看，不派工)", {v: v for v in ("1", "2", "4", "8", "q")})
        profile = {"1": "light", "2": "deep", "q": "quick"}.get(answer, answer)
    if profile == "quick":
        return save(dict(profile=profile), previous)
    catalog = byok_choices()
    models, efforts = {}, {}
    for role, label in ROLES.items():
        mid = previous["models"][role]
        effort = previous["efforts"][role]
        if editing or mid not in catalog:
            mid = ask(label + " model", {str(i): m for i, m in enumerate(catalog, 1)})
            effort = None
        models[role] = mid
        levels = catalog[mid]
        if levels and effort not in levels:
            effort = ask(label + " effort", {v: v for v in levels})
        efforts[role] = effort if levels else "default"
    count, interval = previous["max_concurrency"], previous["launch_interval"]
    if editing:
        count = ask("並行數 (0 不限制)", {str(n): n for n in COUNTS})
        interval = ask("間隔秒數 (0 無間隔)", {str(n): n for n in INTERVALS})
    return save(dict(profile=profile, models=models, efforts=efforts,
                     max_concurrency=count, launch_interval=interval), previous, catalog)
