"""Finite daily capacity shared by jobs, with optional labor and checked external dates."""

from collections import defaultdict

from prototype.review import label, require, units

from .options import eligibility
from .validation import as_day, by_id, fields, objects, positive


def _needs(task, resources):
    requested = {}
    for row in [
        {"resource": task["resource"], "minutes": task["minutes"]},
        *objects(task.get("also", []), "additional resources"),
    ]:
        fields(row, "resource minutes", where="required resource")
        name = row["resource"]
        label(name)
        require(name in resources, f"Unknown resource {name} on {task['job']}")
        require(name not in requested, f"Duplicate resource {name} on {task['job']}")
        requested[name] = positive(row["minutes"])
    return requested


def _routes(tasks, jobs, resources, context, evidence, actions):
    routes = by_id(context.get("routes", []), "alternate route")
    for route in routes.values():
        fields(
            route,
            "id job revision resource minutes plant approved start",
            "also until cost_minor",
            where="alternate route",
        )
        key = route["job"]
        label(key)
        label(route["revision"])
        require(key in tasks, f"No modeled operation for route on job {key}")
        reason = eligibility(route, context, jobs[key]["need"])
        if route["revision"] != jobs[key]["after"]:
            reason = "Different revision"
        if any(
            r["job"] == key and r["adopt"] and r["keep"]
            for r in evidence["effectivity"]
        ):
            reason = "Separate the split revisions before changing routes"
        _needs(route, resources)
        if "cost_minor" in route:
            units(route["cost_minor"])
            require("currency" in context, "Specify currency with route cost")
        route["reason"] = reason
    evidence["routes"] = list(routes.values())
    evidence["routing"] = []
    for action in actions:
        fields(action, "type route", where="route scenario")
        name = action["route"]
        label(name)
        require(name in routes, f"Unknown alternate route {name}")
        route = routes[name]
        require(not route["reason"], f"Route unavailable. {route['reason']}")
        task = tasks[route["job"]]
        require("route" not in task, "Choose one route per operation")
        task.update(
            resource=route["resource"],
            minutes=route["minutes"],
            also=route.get("also", []),
            route=name,
        )
        evidence["routing"].append(route)


def _proposed_slots(action, tasks, evidence):
    if not action:
        return {}
    fields(action, "type provider days", where="proposed operation dates")
    label(action["provider"])
    days = action["days"]
    require(
        isinstance(days, dict) and set(days) == set(tasks),
        "Provide one proposed day for every operation",
    )
    for day in days.values():
        as_day(day)
    evidence["provider"] = action["provider"]
    return days


def _slot(earliest, demand, resources, fixed):
    days = [fixed] if fixed else sorted(resources[next(iter(demand))]["days"])
    limits = []
    for day in days:
        if day < earliest:
            continue
        blocked = [
            name
            for name, minutes in demand.items()
            if resources[name]["days"].get(day, 0) < minutes
        ]
        if blocked:
            limits.append({"day": day, "resources": blocked})
            continue
        for name, minutes in demand.items():
            resources[name]["days"][day] -= minutes
        return day, limits
    require(
        not fixed, "Proposed date violates material readiness or available capacity"
    )
    return None, limits


def _kit(task, job, needs, receipts, context, hypothetical, split):
    if "handoff" not in task:
        return "unconfirmed"
    proof = task["handoff"]
    fields(proof, "checked day revision", "configuration", where="kit handoff")
    if "configuration" in proof:
        label(proof["configuration"])
    require(
        type(proof["checked"]) is bool
        and proof["revision"] == job["after"]
        and as_day(proof["day"]) <= as_day(context["as_of"]),
        f"Verify kit handoff revision and date for {job['id']}",
    )
    if hypothetical:
        return "recheck"
    if not proof["checked"]:
        return "unconfirmed"
    if proof.get("configuration") != context.get("configuration"):
        return "recheck"
    require(
        not split
        and all(x["confirmed_on_time"] == x["required"] for x in needs)
        and all(d <= proof["day"] for d in receipts),
        f"Reconcile kit handoff with material and revision evidence for {job['id']}",
    )
    return "checked"


def production(plan, context, evidence, rows, *, hypothetical, routes, slots):
    evidence.update(routes=[], routing=[])
    if not ({"operations", "resources", "routes"} & context.keys()):
        require(
            not routes and not slots,
            "Supply a production model before proposing routes or dates",
        )
        return []
    require(
        "resources" in context and "operations" in context,
        "Model both work centers and operations",
    )
    resources = by_id(context["resources"], "work center")
    for center in resources.values():
        fields(center, "id days", where="work center")
        days = center["days"]
        require(isinstance(days, dict) and days, "Provide available minutes by date")
        for day, minutes in days.items():
            as_day(day)
            units(minutes)
            require(
                minutes <= 1440,
                "A single work center cannot exceed 1440 minutes per day",
            )
        center["days"] = days.copy()
    jobs = by_id(plan["jobs"], "job")
    tasks = {}
    for task in objects(context["operations"], "operations"):
        fields(
            task,
            "job resource minutes due",
            "delay_cost_minor handoff also",
            where="operation",
        )
        key = task["job"]
        label(key)
        require(
            key in jobs and key not in tasks,
            f"Use one modeled operation per job for {key}",
        )
        _needs(task, resources)
        as_day(task["due"])
        if "delay_cost_minor" in task:
            units(task["delay_cost_minor"])
            require("currency" in context, "Specify currency with delay costs")
        tasks[key] = task.copy()
    _routes(tasks, jobs, resources, context, evidence, routes)
    selected = {r["job"]: r for r in evidence["routing"]}
    fixed = _proposed_slots(slots, tasks, evidence)
    demand = defaultdict(list)
    for line in rows:
        demand[line["job"]].append(line)
    sequence = evidence.get("sequence") or sorted(
        jobs, key=lambda key: (jobs[key]["need"], key)
    )
    forecast = []
    split = {r["job"] for r in evidence["effectivity"] if r["adopt"] and r["keep"]}
    for key in sequence:
        if key not in tasks:
            continue
        task, job, needs = tasks[key], jobs[key], demand[key]
        missing = any(line["unsourced"] for line in needs)
        receipts = [
            a["usable"] for line in needs for a in line["allocations"] if a["usable"]
        ]
        earliest = max(job["need"], context["as_of"], *receipts)
        kit = _kit(task, job, needs, receipts, context, hypothetical, key in split)
        first, limits = None, []
        if not missing:
            first, limits = _slot(
                earliest, _needs(task, resources), resources, fixed.get(key)
            )
            if first and key in selected:
                reason = eligibility(selected[key], context, first)
                require(not reason, f"Route unavailable on {first}. {reason}")
        elif key in fixed:
            raise ValueError(
                f"Cannot schedule job {key} without a source for all its material"
            )
        status = (
            "missing_supply"
            if missing
            else "beyond_horizon"
            if first is None
            else "late"
            if first > task["due"]
            else "conditional"
        )
        forecast.append(
            {
                **task,
                "material_day": None if missing else earliest,
                "kit": kit,
                "first_slot": first,
                "status": status,
                "limits": limits,
            }
        )
    return forecast


def schedule_delta(before, after, material_changes, cost):
    """Value a due-date crossing only where both sides have modeled dates and costs."""
    old = {t["job"]: t for t in before}
    restored, displaced, slipped = [], [], []
    affected = {r["job"] for r in material_changes}
    valued = bool(old) and affected <= old.keys()
    avoided = 0
    for task in after:
        key = task["job"]
        prior = old[key]
        start, end = prior["first_slot"], task["first_slot"]
        if start and (not end or end > start):
            slipped.append(key)
        delta = int(task["status"] == "conditional") - int(
            prior["status"] == "conditional"
        )
        if delta:
            (restored if delta > 0 else displaced).append(key)
        if not start or not end:
            if key in affected or start != end:
                valued = False
            continue
        if delta:
            if "delay_cost_minor" in task:
                avoided += delta * task["delay_cost_minor"]
            else:
                valued = False
    return {
        "production_restored": sorted(restored),
        "production_displaced": sorted(displaced),
        "later_slots": sorted(slipped),
        "break_even_minor": avoided if valued else None,
        "net_avoided_minor": avoided - cost if valued and cost is not None else None,
    }
