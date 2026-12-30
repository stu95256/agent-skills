"""Offline experiment on curated declarations. No repo, model, shell or Git access."""
from copy import deepcopy
from graphlib import TopologicalSorter, CycleError
from itertools import combinations

# Independent input from a fictional approved design and checked-in project.
required = {"AC1": "load", "AC2": "reset-page", "AC3": "keep-sort",
            "AC4": "ignore-late", "AC5": "clear-flow"}
available = {"orders.v2"}
tasks = [
    dict(id="T1", action="Load a real page through client and hook",
         needs=["orders.v2"], gives=["query.v1"], writes=["orders/query.ts"],
         reads=[], owns=["AC1"], checks={"AC1": "load"}),
    dict(id="T2", action="Reset page but keep sort",
         needs=["query.v1"], gives=["filters.v1"], writes=["orders/filter.ts"],
         reads=[], owns=["AC2", "AC3"], checks={"AC2": "reset-page", "AC3": "keep-sort"}),
    dict(id="T3", action="Ignore late response",
         needs=["query.v1"], gives=["latest.v1"], writes=["orders/latest.ts"],
         reads=[], owns=["AC4"], checks={"AC4": "ignore-late"}),
    dict(id="T4", action="Wire clear button to both behaviors",
         needs=["filters.v1", "latest.v1"], gives=[], writes=["orders/page.tsx"],
         reads=["orders/filter.ts"], owns=["AC5"], checks={"AC5": "clear-flow"}),
]


def analyze(rows):
    errors, providers, owners, graph = set(), {}, {}, {}
    for t in rows:
        key = t["id"]
        if key in graph:
            return {"duplicate-id"}, {}
        graph[key] = set(t.get("after", []))
        if not t["writes"] or not t["owns"]:
            errors.add("empty-scope")
        for output in t["gives"]:
            if output in providers or output in available:
                errors.add("duplicate-provider")
            providers[output] = key
        if set(t["checks"]) != set(t["owns"]):
            errors.add("unmapped-check")
        for ac in t["owns"]:
            if ac in owners:
                errors.add("duplicate-owner")
            owners[ac] = key
            if ac not in required or t["checks"].get(ac) != required[ac]:
                errors.add("invalid-check")
    if set(required) - owners.keys():
        errors.add("missing-acceptance")
    for t in rows:
        for item in t["needs"]:
            if item in providers:
                graph[t["id"]].add(providers[item])
            elif item not in available:
                errors.add("missing-provider")
    if any(deps - graph.keys() for deps in graph.values()):
        return errors | {"unknown-task"}, graph
    ancestors = {}
    try:
        for key in TopologicalSorter(graph).static_order():
            ancestors[key] = set(graph[key])
            for parent in graph[key]:
                ancestors[key].update(ancestors[parent])
    except CycleError:
        return errors | {"cycle"}, graph
    for a, b in combinations(rows, 2):
        if a["id"] in ancestors[b["id"]] or b["id"] in ancestors[a["id"]]:
            continue
        for x, y in ((a, b), (b, a)):
            if set(x["writes"]).intersection(y["reads"] + y["writes"]):
                errors.add("unordered-access")
    return errors, graph


def affected(old, new, changed):
    impacted = set(changed)
    while True:
        extra = {k for graph in (old, new) for k, v in graph.items() if v & impacted}
        if extra <= impacted:
            return sorted(impacted)
        impacted.update(extra)


errors, graph = analyze(tasks)
assert not errors
assert graph == {"T1": set(), "T2": {"T1"}, "T3": {"T1"}, "T4": {"T2", "T3"}}
print("derived edges", {k: sorted(v) for k, v in graph.items()})
cases = [
    ("omission", 1, dict(owns=["AC2"], checks={"AC2": "reset-page"}), "missing-acceptance"),
    ("missing test", 1, dict(checks={"AC2": "reset-page"}), "unmapped-check"),
    ("wrong test", 1, dict(checks={"AC2": "load", "AC3": "keep-sort"}), "invalid-check"),
    ("version drift", 1, dict(needs=["query.v2"]), "missing-provider"),
    ("two producers", 2, dict(gives=["filters.v1"]), "duplicate-provider"),
    ("wrong ID", 3, dict(after=["T9"]), "unknown-task"),
    ("duplicate", 2, dict(id="T2"), "duplicate-id"),
    ("cycle", 0, dict(after=["T4"]), "cycle"),
    ("file collision", 2, dict(writes=["orders/filter.ts"]), "unordered-access"),
    ("stale read", 2, dict(reads=["orders/filter.ts"]), "unordered-access"),
    ("no scope", 2, dict(writes=[]), "empty-scope"),
    ("same owner", 2, dict(owns=["AC3"]), "duplicate-owner"),
    ("semantic reversal", 1, dict(action="Reset page and discard sort"), None),
    ("hidden cache", 2, dict(action="Overwrite cache used by T2"), None),
]
for label, index, patch, expected in cases:
    sample = deepcopy(tasks)
    sample[index].update(patch)
    errors, _ = analyze(sample)
    if expected is None:
        assert not errors
    else:
        assert expected in errors, (label, errors)
    print(label, sorted(errors) or "undetected: semantic review needed")

new = {**graph, "T4": {"T3"}}
assert affected(graph, new, {"T2"}) == ["T2", "T4"]
assert affected(graph, new, {"T1"}) == ["T1", "T2", "T3", "T4"]
print("old/new dependency impact checks passed")
