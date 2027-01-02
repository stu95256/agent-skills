"""Interactive review defaults shared by the coordinator and terminal."""
import os
import sys

from review_copilot import byok_choices
from copilot import preferences, settings
from copilot.preferences import ask
from copilot.provider import check_effort

from review_preflight import SEATS

PROFILES = (*SEATS, "quick")
DEFAULT_RETRIES = 2
COUNTS = (0, 3, 6, 9)
INTERVALS = (0, 10, 30, 60, 120)
ROLES = {"primary": "初審", "validator": "驗證"}


def path():
    return settings.config_path().with_name("review.json")


def last(model_vars, effort_vars):
    previous = preferences.read(path())
    if previous is None:
        limits = settings.resolve()
        count = limits["max_concurrency"]
        seconds = limits["launch_interval"]
        previous = dict(profile="deep", max_retries=DEFAULT_RETRIES,
                        models={k: os.getenv(v) or None for k, v in model_vars.items()},
                        efforts={k: os.getenv(v) or "default" for k, v in effort_vars.items()},
                        max_concurrency=count if count in COUNTS else 0 if count == "unlimited" else 6,
                        launch_interval=int(seconds) if seconds in INTERVALS else 10)
        return dict(saved=False, previous=previous)
    previous.setdefault("max_retries", DEFAULT_RETRIES)
    return dict(saved=True, previous=previous)


def validate(value, catalog):
    if value["profile"] not in PROFILES:
        raise ValueError("invalid review profile")
    for key, choices in (("max_concurrency", COUNTS), ("launch_interval", INTERVALS)):
        if type(value[key]) is not int or value[key] not in choices:
            raise ValueError(f"invalid {key}")
    retries = value.get("max_retries", DEFAULT_RETRIES)
    if type(retries) is not int or retries < 0:
        raise ValueError("invalid max_retries")
    if set(value) - {"max_retries"} != {"profile", "models", "efforts", "max_concurrency", "launch_interval"}:
        raise ValueError("unexpected review settings")
    preferences.validate_roles(value, ROLES)
    for role, mid in value["models"].items():
        if mid not in catalog:
            raise ValueError(f"choose a current Copilot model for {role}")
        effort = check_effort(value["efforts"][role], catalog[mid])
        if catalog[mid] and effort not in catalog[mid]:
            raise ValueError(f"choose a current Copilot effort for {role}")


def save(value, previous, catalog=None):
    if value["profile"] == "quick":
        value = dict(previous, profile="quick")
    else:
        value = {"max_retries": DEFAULT_RETRIES, **value}
        validate(value, byok_choices() if catalog is None else catalog)
    preferences.write(path(), value)
    return value


def interactive(saved, previous):
    print("上次設定" if saved else "首次預設", f'{SEATS[previous["profile"]]} 次' if previous["profile"] in SEATS else "單人快看", file=sys.stderr)
    preferences.display_roles(previous, ROLES)
    retries = previous["max_retries"]
    print("每個工作最多重試", retries, "次，並行數", previous["max_concurrency"] or "0 (不限制)",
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
        current = (None, None) if editing else (previous["models"][role], previous["efforts"][role])
        models[role], efforts[role] = preferences.choose_role(label, catalog, current=current)
        if editing and role == "primary":
            while True:
                answer = preferences.prompt("初審與驗證每個工作最多重試幾次？(0 不重試，Enter 取消) > ")
                if answer.isascii() and answer.isdecimal():
                    retries = int(answer)
                    break
                print("請輸入非負整數", file=sys.stderr)
    count, interval = previous["max_concurrency"], previous["launch_interval"]
    if editing:
        count = ask("並行數 (0 不限制)", {str(n): n for n in COUNTS})
        interval = ask("間隔秒數 (0 無間隔)", {str(n): n for n in INTERVALS})
    return save(dict(profile=profile, max_retries=retries, models=models, efforts=efforts,
                     max_concurrency=count, launch_interval=interval), previous, catalog)
