"""Shared preference storage and terminal controls. Workflows own their policies."""
import json
import os
from pathlib import Path
import sys
import tempfile

from .codec import load_object
from .models import valid_model_id
from .provider import check_effort


def read(path: Path):
    """Only a missing file means first use. Never silently reset corrupt preferences."""
    try:
        with path.open("rb") as stream:
            data = stream.read(4_194_305)
    except FileNotFoundError:
        return None
    if len(data) > 4_194_304:
        raise ValueError("preferences exceed 4 MiB")
    return load_object(data.decode("utf-8-sig"))


def write(path: Path, value: dict):
    """Replace a validated preference object atomically on the same filesystem."""
    if not isinstance(value, dict):
        raise ValueError("expected a preferences object")
    data = json.dumps(value, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        tmp.write_text(data, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def validate_roles(value, roles):
    """Check structure and syntax only. Catalog membership and authorization are separate."""
    for key in ("models", "efforts"):
        if not isinstance(value.get(key), dict) or value[key].keys() != roles.keys():
            raise ValueError("invalid " + key)
    for role, mid in value["models"].items():
        if not isinstance(mid, str) or not valid_model_id(mid):
            raise ValueError(f"invalid model for {role}")
        check_effort(value["efforts"][role])


def display_roles(value, labels):
    for role, label in labels.items():
        print(label, value["models"][role] or "未設定", value["efforts"][role], file=sys.stderr)


class Cancelled(ValueError):
    """The user chose to stop or the input stream closed."""


def prompt(label, *, cancel="selection cancelled"):
    print(label, end="", flush=True, file=sys.stderr)
    answer = sys.stdin.readline().strip()
    if not answer:
        raise Cancelled(cancel)
    return answer


def ask(label, choices):
    """A mapping supplies explicit answer keys. Sequences use one-based numbers."""
    menu = choices if isinstance(choices, dict) else {str(i): v for i, v in enumerate(choices, 1)}
    if not menu:
        raise ValueError(f"no choices for {label}")
    print(label, " / ".join(k if k == str(v) else f"{k} ({v})" for k, v in menu.items()), file=sys.stderr)
    while True:
        answer = prompt("請選擇，Enter 取消 > ")
        if answer in menu:
            return menu[answer]


def choose_role(label, catalog, *, current=(None, None), numbered_efforts=False):
    """Reuse an available pair or ask for the missing choices from a role's filtered catalog."""
    mid, effort = current
    if mid not in catalog:
        mid = ask(label + "模型", list(catalog))
        effort = None
    levels = catalog[mid]
    if not levels:
        return mid, "default"
    if effort not in levels:
        effort = ask(label + "推理強度", levels if numbered_efforts else {v: v for v in levels})
    return mid, effort
