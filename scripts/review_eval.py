"""Create isolated review exercises or score a manually adjudicated run."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

# Keep expected answers out of the exercise repositories.
# case -> (domain, mode, expected specialist, known defect)
CASES = {
    "a": ("frontend", "staged", "query-cache-review", "locale change reuses stale results"),
    "b": ("backend", "branch", "idempotency-patterns", None),
    "c": ("frontend", "staged", "query-cache-review", None),
    "d": ("backend", "branch", "idempotency-patterns", "second shop's request is suppressed"),
}


def sources(case: str) -> tuple[str, str, str, str]:
    if case in ("a", "c"):
        # A small application-owned query cache with explicit matching semantics.
        name = "catalog.ts"
        base = '''const cache = new Map<string, string>();
const labels = { en: "Cart", fr: "Panier" };
type Locale = keyof typeof labels;

function queryKey(shop: number, locale: Locale) {
  return JSON.stringify(["label", shop, locale]);
}

// Called after each locale or shop switch in the same tab.
export function cartLabel(shop: number, locale: Locale) {
  const key = queryKey(shop, locale);
  if (!cache.has(key)) cache.set(key, labels[locale]);
  return cache.get(key)!;
}
'''
        good = base.replace('["label", shop, locale]', '["shop", shop, "cart", locale]')
        bad = good.replace('shop, "cart", locale', 'shop, "cart"')
    else:
        name = "JobQueue.java"
        base = '''import java.util.HashSet;
import java.util.Set;

// One instance serves all shops for the lifetime of this single-threaded worker.
final class JobQueue {
    private final Set<String> accepted = new HashSet<>();

    // Return true exactly once per (shop, request). Request numbers restart per shop.
    boolean accept(int shop, int request) {
        String key = shop + ":" + request;
        return accepted.add(key);
    }
}
'''
        good = base.replace('shop + ":" + request', 'request + "@" + shop')
        bad = good.replace('request + "@" + shop', 'Integer.toString(request)')
    return (name, base, bad, good) if CASES[case][3] else (name, base, good, bad)


def create(case: str) -> Path:
    repo = Path(tempfile.mkdtemp(prefix="review-case-"))

    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=Review Fixture",
                        "-c", "user.email=review@example.invalid", "-c", "commit.gpgSign=false",
                        "-c", "core.autocrlf=false", "-c", "core.hooksPath=" + str(repo / ".git/no-hooks"),
                        *args], env=env, check=True)

    name, base, change, local = sources(case)
    git("init", "-q", "-b", "master")
    path = repo / name
    path.write_bytes(base.encode())
    git("add", name)
    git("commit", "-qm", "Initial version")
    git("checkout", "-qb", "topic")
    path.write_bytes(change.encode())
    git("add", name)
    if CASES[case][1] == "branch":
        git("commit", "-qm", "Change key format")
        path.write_bytes(local.encode())
        git("add", name)
    else:
        path.write_bytes(local.encode())
    return repo


def score(rows: dict) -> dict:
    """One complete four-case run. Missing cases must never inflate recall."""
    if not isinstance(rows, dict) or set(rows) != set(CASES):
        raise ValueError("Supply one adjudication per case a through d")
    tp = fp = clean_fp = incomplete = routes = 0
    for case, (_, _, specialist, defect) in CASES.items():
        row = rows[case]
        if (type(row["hit"]) is not bool or (row["hit"] and not defect)
                or type(row["false_positives"]) is not int or row["false_positives"] < 0
                or type(row["incomplete"]) is not bool
                or not isinstance(row["specialists"], list)
                or not all(isinstance(x, str) for x in row["specialists"])):
            raise ValueError(f"Invalid adjudication for {case}")
        tp += row["hit"]
        fp += row["false_positives"]
        clean_fp += not defect and row["false_positives"] > 0
        incomplete += row["incomplete"]
        routes += set(row["specialists"]) == {specialist}
    counts = [row.get("tokens") for row in rows.values()]
    if any(v is not None and (type(v) is not int or v <= 0) for v in counts):
        raise ValueError("Use actual positive token counts or omit tokens")
    tokens = sum(counts) if None not in counts else None
    defects = sum(bool(c[3]) for c in CASES.values())
    return {"precision": tp / (tp + fp) if tp + fp else None, "recall": tp / defects,
            "clean_cases_with_false_alarm": clean_fp, "incomplete": incomplete,
            "specialist_exact_match": routes / len(rows), "total_tokens": tokens,
            "tokens_per_known_hit": tokens / tp if tokens and tp else None}


def compare(deep: dict, light: dict, quick: dict) -> dict:
    """Compare three separately adjudicated rounds without inferring unobserved costs."""
    comparison = {}
    for profile, rows in (("deep", deep), ("light", light), ("quick", quick)):
        report = score(rows)
        report.update(
            false_positives=sum(row["false_positives"] for row in rows.values()),
            false_negatives=sum(bool(case[3]) and not rows[key]["hit"] for key, case in CASES.items()),
            incomplete_rate=report["incomplete"] / len(CASES),
        )
        for field in ("elapsed_seconds", "ai_credits"):
            values = [row.get(field) for row in rows.values()]
            if any(v is not None and (type(v) not in (int, float) or v < 0 or not math.isfinite(v))
                   for v in values):
                raise ValueError(f"Invalid measured {field} for {profile}")
            report[field] = sum(values) if None not in values else None
        if profile == "deep":
            for row in rows.values():
                extra = row.get("second_only")
                if extra is not None and (type(extra) is not bool or (extra and not row["hit"])):
                    raise ValueError("second_only requires a known defect found exclusively by the second seat")
            hits = [row.get("second_only") for row in rows.values() if row["hit"]]
            report["second_only_known_hits"] = sum(hits) if None not in hits else None
        comparison[profile] = report
    return comparison


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--create", choices=[*CASES, "all"])
    action.add_argument("--score", type=Path)
    action.add_argument("--compare", type=Path, nargs=3, metavar=("DEEP", "LIGHT", "QUICK"))
    args = parser.parse_args()
    if args.create:
        for key in CASES if args.create == "all" else [args.create]:
            print(key, *CASES[key][:2], create(key))
    elif args.compare:
        rounds = [json.loads(p.read_text(encoding="utf-8-sig")) for p in args.compare]
        print(json.dumps(compare(*rounds), indent=2))
    else:
        print(json.dumps(score(json.loads(args.score.read_text(encoding="utf-8-sig"))), indent=2))
