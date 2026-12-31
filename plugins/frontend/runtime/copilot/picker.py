"""Interactive model and reasoning effort selection for named roles."""
import sys

from .provider import check_effort


def pick_roles(catalog, labels, configured=None, presets=None):
    selected = dict(configured or {})
    presets = dict(presets or {})
    if not catalog or not selected.keys() <= labels.keys() or not presets.keys() <= labels.keys():
        raise ValueError("invalid BYOK catalog or role")
    if any(mid not in catalog for mid in selected.values()):
        raise ValueError("configured model is absent from the BYOK catalog")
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
                raise ValueError("model selection cancelled")
            if len(numbers) == 1:
                numbers *= len(missing)
            if len(numbers) == len(missing) and all(n in menu for n in numbers):
                selected.update(zip(missing, (menu[n] for n in numbers)))
                break
    efforts = {role: check_effort(value, catalog[selected[role]]) for role, value in presets.items()}
    pending = [role for role in labels if role not in efforts and catalog[selected[role]]]
    for index, role in enumerate(pending):
        mid = selected[role]
        menu = ["default", *catalog[mid]]
        remaining = pending[index:]
        common = [level for level in menu if level == "default" or
                  all(level in catalog[selected[key]] for key in remaining)]
        print(f"{labels[role]} {mid} effort（default 使用模型預設值）", file=sys.stderr)
        print("  ".join(f"{i}. {level}" for i, level in enumerate(menu, 1)), file=sys.stderr)
        if len(remaining) > 1:
            print("輸入 all 加等級可套用到剩餘角色，例如 all default。可共用 " + "、".join(common), file=sys.stderr)
        while True:
            print("請輸入編號或等級，按 Enter 取消 > ", end="", flush=True, file=sys.stderr)
            answer = sys.stdin.readline().strip()
            if not answer:
                raise ValueError("effort selection cancelled")
            shared = answer.startswith("all ")
            value = answer.removeprefix("all ").strip()
            if value in {str(i) for i in range(1, len(menu) + 1)}:
                value = menu[int(value) - 1]
            if value in (common if shared else menu):
                break
        if shared:
            efforts.update(dict.fromkeys(remaining, value))
            break
        efforts[role] = value
    return selected, {role: efforts.get(role, "default") for role in labels}
