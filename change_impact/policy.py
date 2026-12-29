"""Project approved releases onto demand and protect stock before shared allocation."""

from collections import Counter
from copy import deepcopy

from prototype.review import (
    allocate,
    changes_in_coverage,
    explode,
    label,
    require,
    review,
)

from .validation import as_day, fields, objects, positive


def resolve_releases(plan, context):
    """Compute applicable pieces before expanding, retaining old pieces explicitly."""
    if "effectivity" not in context:
        return []
    rules = {}
    jobs = {j["id"]: j for j in plan["jobs"]}
    for rule in objects(context["effectivity"], "effectivity"):
        fields(
            rule,
            "job revision release plant approved start effective_on",
            "until serial_from serial_through serials lot_units lots configuration all_units",
            where="release assignment",
        )
        for key in ("job", "revision", "release", "plant"):
            label(rule[key])
        key = rule["job"]
        require(
            key in jobs and key not in rules,
            f"Ambiguous or unknown release on job {key}",
        )
        job = jobs[key]
        require(
            rule["revision"] == job["after"], f"Release revision differs on job {key}"
        )
        require(
            type(rule["approved"]) is bool, f"Confirm release approval on job {key}"
        )
        start, event = as_day(rule["start"]), as_day(rule["effective_on"])
        end = as_day(rule["until"]) if "until" in rule else None
        require(end is None or start < end, f"Invalid release window for {key}")
        applicable = job["qty"]
        serials = []
        lots = {}
        by_lot = bool(rule.keys() & {"lots", "lot_units"})
        by_serial = bool(rule.keys() & {"serials", "serial_from", "serial_through"})
        require(
            sum((by_lot, by_serial, "all_units" in rule)) == 1
            and rule.get("all_units", True) is True,
            f"Confirm one release scope for {key}. Supply serials, lots or explicit all_units approval.",
        )
        if by_lot:
            scope, counts = rule.get("lots"), rule.get("lot_units")
            require(
                isinstance(counts, dict) and isinstance(scope, list) and scope,
                f"Provide eligible lots and a count by lot on {key}",
            )
            for name in [*scope, *counts]:
                label(name)
            require(
                len(set(scope)) == len(scope)
                and sum(map(positive, counts.values())) == job["qty"],
                f"Check lot quantities and eligibility for {key}",
            )
            lots = {name: n for name, n in counts.items() if name in scope}
            applicable = sum(lots.values())
        if by_serial:
            low, high = rule.get("serial_from"), rule.get("serial_through")
            series = rule.get("serials")
            require(
                isinstance(series, list) and len(series) == job["qty"],
                f"Supply one serial per unit for {key}",
            )
            require(
                all(
                    isinstance(s, str) and s.isascii() and s.isdecimal()
                    for s in [low, high, *series]
                ),
                f"Provide fixed-width decimal serials and endpoints on {key}",
            )
            require(
                all(len(s) == len(low) for s in [high, *series])
                and low <= high
                and len(set(series)) == len(series),
                f"Ambiguous serials on {key}",
            )
            serials = [s for s in series if low <= s <= high]
            applicable = len(serials)

        reason = "Effective for the specified build"
        if "configuration" in rule:
            label(rule["configuration"])
            require(
                "configuration" in context, f"Confirm accepted configuration on {key}"
            )
        if not rule["approved"]:
            reason = "Release is unapproved"
            applicable = 0
        elif context["plant"] != rule["plant"]:
            reason = "Release is for another plant"
            applicable = 0
        elif (
            "configuration" in rule
            and rule["configuration"] != context["configuration"]
        ):
            reason = "Release is for another configuration"
            applicable = 0
        elif event < start or (end and event >= end):
            reason = "Build is outside the effective dates"
            applicable = 0
        elif applicable != job["qty"]:
            reason = (
                "Only specified lots qualify"
                if "lots" in rule
                else "Only serials in the release range qualify"
            )
        if not applicable:
            serials, lots = [], {}
        adopted = set(serials)
        rules[key] = {
            **rule,
            "adopt": applicable,
            "keep": job["qty"] - applicable,
            "applicable_serials": serials,
            "reason": reason,
            "applicable_lots": lots,
            "kept_serials": [s for s in rule.get("serials", []) if s not in adopted],
            "kept_lots": {
                k: v for k, v in rule.get("lot_units", {}).items() if k not in lots
            },
        }
    for job in jobs.values():
        key = job["id"]
        if job["before"] != job["after"]:
            require(key in rules, f"Which release authorizes job {key}?")
        if key in rules and rules[key]["adopt"] == 0:
            job["after"] = job["before"]
    return list(rules.values())


def _free_pool(plan, reservations):
    free = deepcopy(plan["stock"])
    holds = {}
    jobs = {j["id"] for j in plan["jobs"]}
    for row in objects(reservations, "reservations"):
        fields(row, "job part qty", where="protected stock")
        job, part = row["job"], row["part"]
        label(job)
        label(part)
        require(job in jobs and part in free, f"Unknown reservation for {job}, {part}")
        require((job, part) not in holds, f"Duplicate reservation for {job}, {part}")
        amount = positive(row["qty"])
        holds[job, part] = amount
        free[part]["held"] += amount
        require(free[part]["held"] <= free[part]["on_hand"], f"Over-reserved {part}")
    return free, holds


def _allocate(plan, free, holds, jobs, demand):
    """Delegate the remainder to the established, date-ordered engine."""
    residual, used = [], Counter()
    for job in jobs:
        key = job["id"]
        needs = {}
        for part, qty in demand[key].items():
            if qty:
                reserved = min(qty, holds.get((key, part), 0))
                used[key, part] = reserved
                needs[part] = {"part": part, "qty": qty - reserved}
        residual.append(needs)
    rows = allocate({**plan, "stock": free}, jobs, residual)
    for row in rows:
        reserved = used[row["job"], row["part"]]
        if reserved:
            row["required"] += reserved
            row["on_time"] += reserved
            row["allocations"].insert(
                0,
                {
                    "receipt": None,
                    "usable": None,
                    "qty": reserved,
                    "late": False,
                    "reserved": True,
                },
            )
    return rows, used


def calculate(plan, context, evidence, replacements=()):
    """Preserve review() for ordinary packets. Only augment demand when policy requires it."""
    decisions = evidence["effectivity"]
    reservations = context.get("reservations", [])
    free, holds = _free_pool(plan, reservations)
    split = {row["job"]: row for row in decisions if row["adopt"] and row["keep"]}
    # Compare only the changed segment. The retained segment is common to both sides.
    jobs = sorted(plan["jobs"], key=lambda j: (j["need"], j["id"]))
    view = [
        {**j, "qty": split[j["id"]]["adopt"]} if j["id"] in split else j for j in jobs
    ]
    result = review({**plan, "jobs": view})
    if not split and not holds and not replacements and not evidence.get("sequence"):
        return result

    used = {}
    for side in ("before", "after"):
        demand = {j["id"]: Counter() for j in jobs}
        for line in result[side]:
            demand[line["job"]][line["part"]] = line["required"]
        for job in jobs:
            key = job["id"]
            if key in split:
                kept = split[key]["keep"]
                for _, leaf in explode(plan["assemblies"], job["before"], kept):
                    demand[key][leaf["part"]] += leaf["qty"]
        if side == "after":
            for change in replacements:
                amounts = demand[change["job"]]
                amounts[change["part"]] -= change["qty"]
                require(
                    amounts[change["part"]] >= 0,
                    "Substitution exceeds applicable demand",
                )
                amounts[change["alternative"]] += change["replacement_qty"]
        if side == "after" and evidence.get("sequence"):
            index = {job["id"]: job for job in jobs}
            jobs = [index[key] for key in evidence["sequence"]]
        result[side], used[side] = _allocate(plan, free, holds, jobs, demand)

    evidence["reservations"] = [
        {
            "job": job,
            "part": part,
            "qty": qty,
            "unused_before": qty - used["before"][job, part],
            "unused_after": qty - used["after"][job, part],
        }
        for (job, part), qty in holds.items()
    ]
    result["risks"] = changes_in_coverage(jobs, result["before"], result["after"])
    return result
