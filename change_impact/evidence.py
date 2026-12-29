"""Reconcile every counted unit back to an occurrence and a source of supply."""

from collections import Counter, defaultdict

from prototype.review import explode, require


def _path(assemblies, lookup, parent, slots):
    steps = []
    for slot in slots:
        child, count = assemblies[parent][slot]
        steps.append(
            {
                "parent": parent,
                "slot": slot,
                "child": child,
                "factor": count,
                "record": lookup.get(parent, {}).get(slot),
            }
        )
        parent = child
    return steps


def _requirements(document, evidence, side):
    plan = document["plan"]
    lookup = document.get("records", {}).get("assemblies", {})
    rules = {r["job"]: r for r in evidence["effectivity"]}
    replacements = defaultdict(list)
    if side == "after":
        for swap in evidence["substitutions"]:
            replacements[swap["job"], swap["revision"], tuple(swap["slots"])].append(
                swap
            )
    for job in sorted(plan["jobs"], key=lambda j: (j["need"], j["id"])):
        key = job["id"]
        segments = [(job[side], job["qty"])]
        if side == "after" and key in rules:
            rule = rules[key]
            segments = [(job["before"], rule["keep"]), (job["after"], rule["adopt"])]
            if job["before"] == job["after"]:
                segments = [(job["before"], job["qty"])]
        for revision, count in segments:
            if not count:
                continue
            for path, item in explode(plan["assemblies"], revision, count):
                remaining = item["qty"]
                source = {
                    "job": key,
                    "revision": revision,
                    "units": count,
                    "slots": list(path),
                    "path": _path(plan["assemblies"], lookup, revision, path),
                }
                for swap in replacements.get((key, revision, path), ()):
                    remaining -= swap["qty"]
                    yield {
                        **source,
                        "part": swap["alternative"],
                        "qty": swap["replacement_qty"],
                        "approval": swap["id"],
                        "replaces": swap["qty"],
                    }
                if remaining:
                    yield {**source, "part": item["part"], "qty": remaining}


def trace_requirements(document, evidence, result):
    requirements = {}
    for side in ("before", "after"):
        rows = list(_requirements(document, evidence, side))
        totals = Counter()
        for row in rows:
            totals[row["job"], row["part"]] += row["qty"]
        allocated = {(r["job"], r["part"]): r["required"] for r in result[side]}
        require(totals == allocated, "Occurrence totals do not reconcile with demand")
        requirements[side] = rows
    return requirements


def balances(document, evidence, rows):
    unassigned = Counter(
        {
            part: stock["on_hand"] - stock["held"]
            for part, stock in document["plan"]["stock"].items()
        }
    )
    open_qty, protected, used_protection, pending = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    for row in evidence.get("reservations", []):
        protected[row["part"]] += row["qty"]
    for row in document["plan"]["receipts"]:
        open_qty[row["part"]] += row["qty"]
    for row in evidence["sourcing"]:
        open_qty[row["part"]] += row["pieces"]
    for order in evidence.get("orders", []):
        for event in order["arrivals"]:
            if event["state"] == "inspection":
                pending[order["part"]] += event["qty"]
    for row in rows:
        part = row["part"]
        require(
            row["required"] == row["on_time"] + row["late"] + row["unsourced"]
            and sum(x["qty"] for x in row["allocations"])
            == row["required"] - row["unsourced"],
            f"Demand does not balance on {row['job']}, {part}",
        )
        for use in row["allocations"]:
            qty = use["qty"]
            if use["kind"] == "protected":
                used_protection[part] += qty
            elif use["kind"] in ("stock", "cleared"):
                unassigned[part] -= qty
            elif use["kind"] == "inspection":
                pending[part] -= qty
            else:
                open_qty[part] -= qty
    balances = {}
    for part, qty in unassigned.items():
        values = {
            "idle_stock": qty - protected[part],
            "unused_protected": protected[part] - used_protection[part],
            "unused_incoming": open_qty[part],
            "unused_pending": pending[part],
        }
        require(min(values.values()) >= 0, f"Supply does not balance for {part}")
        balances[part] = values
    return balances


def exposure(document, base, trial):
    """Unused within the submitted orders only. Never infer a write-off."""
    before = balances(document, base.evidence, base.result["before"])
    return [
        {
            "part": part,
            "before": before[part],
            "proposed": base.balances[part],
            "after": trial.balances[part],
        }
        for part in sorted(before)
    ]
