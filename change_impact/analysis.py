"""Reproducible, read-only decision evidence and scenario comparisons."""

from collections import Counter
from copy import deepcopy
from itertools import combinations

from prototype.review import changes_in_coverage

from .capacity import schedule_delta
from .decision import project
from .evidence import exposure, trace_requirements
from .planning import evaluate
from .snapshot import RULES, Snapshot, digest, encode
from .validation import objects

REVIEW = "change-impact.review/2"


def _path_records(plan, records, jobs, change):
    trace = {}
    for side in ("before", "after"):
        parent = jobs[change["job"]][side]
        steps = []
        if change[side]:
            for slot in change["slots"]:
                steps.append(
                    records.get("assemblies", {})
                    .get(parent, {})
                    .get(slot, {"parent": parent, "slot": slot})
                )
                parent = plan["assemblies"][parent][slot][0]
        trace[side] = steps
    return trace


def _rows(lines):
    return {(x["job"], x["part"]): x for x in lines}


def _short(row):
    return row.get("unsourced", 0) + row.get("late", 0)


def _last_use(row):
    return max(
        (x["usable"] for x in row.get("allocations", []) if x.get("usable")),
        default=None,
    )


def _late_movements(before, after):
    """Match the first, second, ... sourced pieces without expanding large counts.

    Treat all on-time pieces as one group. A loss of on-time coverage has
    its own warning. New supply for a previously unsourced piece cannot
    make an old allocation later just by extending the final receipt date.
    """

    def groups(row):
        quantities = Counter()
        for use in row.get("allocations", []):
            day = use["usable"] if use.get("late", True) else None
            quantities[day or ""] += use["qty"]
        return iter(sorted(quantities.items()))

    old, new = groups(before), groups(after)
    prior_day, prior_qty = next(old, ("", 0))
    next_day, next_qty = next(new, ("", 0))
    delayed, earlier = [], []
    while prior_qty and next_qty:
        matched = min(prior_qty, next_qty)
        if prior_day and next_day > prior_day:
            delayed.append({"qty": matched, "from": prior_day, "to": next_day})
        elif next_day and next_day < prior_day:
            earlier.append({"qty": matched, "from": prior_day, "to": next_day})
        prior_qty -= matched
        next_qty -= matched
        if not prior_qty:
            prior_day, prior_qty = next(old, ("", 0))
        if not next_qty:
            next_day, next_qty = next(new, ("", 0))
    return delayed, earlier


def _state(before, after):
    if not before:
        return "new"
    if not after:
        return "resolved"
    if before < after:
        return "worse"
    return "improved" if before > after else "existing"


def _findings(result, jobs, sequence=None):
    """Keep engineering deltas distinct from hypothetical substitutions."""
    new = _rows(result["after"])
    index = {}
    deltas = Counter()
    for i, change in enumerate(result["changes"]):
        parts = set()
        for side, sign in (("before", -1), ("after", 1)):
            if item := change[side]:
                key = change["job"], item["part"]
                deltas[key] += sign * item["qty"]
                parts.add(key)
        for key in parts:
            index.setdefault(key, []).append(i)
    order = {key: (job["need"], key) for key, job in jobs.items()}
    if sequence:
        order = {key: rank for rank, key in enumerate(sequence)}
    drivers = {}
    for key in sorted(index, key=lambda k: order[k[0]]):
        delta = deltas[key]
        if delta:
            drivers.setdefault(key[1], []).append(
                {"job": key[0], "delta": delta, "changes": index[key]}
            )
    findings = []
    for risk in result["risks"]:
        job, part = risk["job"], risk["part"]
        row = new.get((job, part), {})
        findings.append(
            {
                **risk,
                "state": _state(risk["short_before"], risk["short_after"]),
                "need": jobs[job]["need"],
                "late": row.get("late", 0),
                "unsourced": risk["unsourced_after"],
                "drivers": [
                    d for d in drivers.get(part, []) if order[d["job"]] <= order[job]
                ],
            }
        )
    return sorted(findings, key=lambda r: (order[r["job"]], r["part"]))


def compare_coverage(initial, alternative):
    """Compare the proposed plan to the scenario. Keep transferred harm visible."""
    old, new = _rows(initial), _rows(alternative)
    differences, first, last = [], set(), set()
    for job, part in sorted(old.keys() | new.keys()):
        a, b = old.get((job, part), {}), new.get((job, part), {})
        was, now = _short(a), _short(b)
        if was:
            first.add(job)
        if now:
            last.add(job)
        if a != b:
            prior_day, later_day = _last_use(a), _last_use(b)
            reasons = []
            if was < now:
                reasons.append("more_short")
            if b.get("unsourced", 0) > a.get("unsourced", 0):
                reasons.append("source_lost")
            if min(a.get("confirmed_on_time", 0), b.get("required", 0)) > b.get(
                "confirmed_on_time", 0
            ):
                reasons.append("confirmation_lost")
            delayed, earlier = _late_movements(a, b)
            if delayed:
                reasons.append("later_supply")
            differences.append(
                {
                    "job": job,
                    "part": part,
                    "short_before": was,
                    "short_after": now,
                    "gain": was - now,
                    "unsourced_before": a.get("unsourced", 0),
                    "unsourced_after": b.get("unsourced", 0),
                    "on_time_before": a.get("on_time", 0),
                    "on_time_after": b.get("on_time", 0),
                    "required_before": a.get("required", 0),
                    "required_after": b.get("required", 0),
                    "confirmed_before": a.get("confirmed_on_time", 0),
                    "confirmed_after": b.get("confirmed_on_time", 0),
                    "last_usable_before": prior_day,
                    "last_usable_after": later_day,
                    "delayed_supply": delayed,
                    "earlier_supply": earlier,
                    "loss_reasons": reasons,
                }
            )
    return {
        "differences": differences,
        "restored_jobs": sorted(first - last),
        "newly_short_jobs": sorted(last - first),
        "remaining_jobs": sorted(last),
        "losses": [d for d in differences if d["loss_reasons"]],
    }


def _effect(base, trial):
    effect = compare_coverage(base.result["after"], trial.result["after"])
    old_cost, new_cost = base.evidence["cost_minor"], trial.evidence["cost_minor"]
    cost = (
        new_cost - old_cost if old_cost is not None and new_cost is not None else None
    )
    tasks = trial.evidence["production"]
    changed_jobs = {x["job"] for x in effect["differences"]}
    effect.update(
        cost_minor=cost,
        stock_changes=[
            {"part": part, "before": base.balances[part], "after": trial.balances[part]}
            for part in sorted(base.balances)
            if base.balances[part] != trial.balances[part]
        ],
        production_limits=[
            {key: t[key] for key in ("job", "due", "first_slot", "status")}
            for t in tasks
            if t["status"] != "conditional"
        ],
        unmodeled_jobs=sorted(changed_jobs - {t["job"] for t in tasks}),
        **schedule_delta(
            base.evidence["production"],
            trial.evidence["production"],
            effect["differences"],
            cost,
        ),
    )
    return effect


def _candidates(snapshot, selected, current, base):
    """Only claim a gain after re-evaluating every competing order."""
    suggestions = []
    trials = 0
    omitted = 0
    # Preserve all findings even when a large packet needs individual, manual previews.
    limit = min(64, max(1, 200_000 // max(len(current.result["after"]), 1)))

    def test_option(row, action, **details):
        nonlocal trials, omitted
        if trials >= limit or len(selected) >= 100:
            omitted += 1
            return
        trials += 1
        job, part = row["job"], row["part"]
        item = {
            "kind": action["type"],
            "job": job,
            "part": part,
            "need": row["need"],
            "qty": action.get("qty"),
            **details,
        }
        try:
            trial = evaluate(snapshot, selected + [action])
        except ValueError as exc:
            # The original evaluation succeeded. This particular change is infeasible.
            suggestions.append({**item, "outcome": "blocked", "reason": str(exc)})
            return
        effect = _effect(current, trial)
        change = _rows(effect["differences"]).get((job, part), {})
        gain = change.get("gain", 0)
        if action["type"] == "source":
            sourcing = trial.evidence["sourcing"][-1]
            item["usable"] = sourcing["first_usable"][:10]
            item.update(
                {k: sourcing[k] for k in ("packs", "pieces", "excess", "cost_minor")}
            )
        if effect["losses"] or effect["later_slots"]:
            outcome = "displaces"
        elif action["type"] == "route":
            outcome = "effective" if job in effect["production_restored"] else "none"
        elif gain <= 0:
            outcome = "none"
        elif job in effect["remaining_jobs"]:
            outcome = "partial"
        elif any(
            t["job"] == job and t["status"] != "conditional"
            for t in trial.evidence["production"]
        ):
            outcome = "capacity"
        else:
            outcome = "effective"
        if action["type"] == "move":
            # One move may free another receipt, even for a different job.
            # A row can benefit without the originating job recovering fully.
            item["also_for"] = [
                d["job"]
                for d in effect["differences"]
                if outcome != "displaces"
                and d["job"] != job
                and d["part"] == part
                and d["gain"] > 0
            ]
        suggestions.append(
            {
                **item,
                "proposal": action,
                "gain": gain,
                "effect": effect,
                "outcome": outcome,
            }
        )

    used_offers = {x["id"] for x in current.evidence["sourcing"]}
    original = _rows(base.result["after"]) if selected else {}
    preceding = set()
    for row in current.result["after"]:
        job, part, need = row["job"], row["part"], row["need"]
        preceding.add((job, part))
        moves = {}
        for use in row["allocations"]:
            if use["kind"] == "inspection":
                suggestions.append(
                    {
                        "kind": "inspect",
                        "job": job,
                        "part": part,
                        "need": need,
                        "line": use["order"],
                        "arrival": use["receipt"],
                        "qty": use["qty"],
                        "usable": use["usable"],
                    }
                )
                continue
            if not use["late"]:
                continue
            name = use["receipt"]
            if use["kind"] != "scheduled" or need < current.evidence.get("as_of", ""):
                suggestions.append(
                    {
                        "kind": "replan",
                        "job": job,
                        "part": part,
                        "need": need,
                        "qty": use["qty"],
                        "line": name,
                    }
                )
                continue
            moves[name, use["qty"]] = None
        # An earlier move can swap which line serves which job. The original
        # late line may still be open and restore both jobs on the earlier date.
        # Re-evaluate only its remaining balance against current demand.
        if _short(row) and need >= current.evidence.get("as_of", ""):
            for use in original.get((job, part), {}).get("allocations", []):
                if use["late"] and use["kind"] == "scheduled":
                    name = use["receipt"]
                    qty = min(use["qty"], _short(row), current.supply[name]["qty"])
                    if qty:
                        moves[name, qty] = None
        for name, qty in moves:
            line = current.supply[name]
            action = {"type": "move", "line": name, "usable": need, "qty": qty}
            test_option(row, action, line=name, usable=line["usable"])
        if _short(row):
            for rule in current.evidence["substitutes"]:
                if (
                    (rule["job"], part) in preceding
                    and rule["part"] == part
                    and rule["remaining"]
                ):
                    group = rule["replace"]
                    qty = (
                        min(
                            rule["remaining"] // group,
                            (_short(row) + group - 1) // group,
                        )
                        * group
                    )
                    if qty:
                        test_option(
                            row,
                            {"type": "substitute", "approval": rule["id"], "qty": qty},
                            alternative=rule["alternative"],
                            slots=rule["slots"],
                            target_job=rule["job"],
                            replacement_qty=qty // group * rule["with"],
                        )
        if row["unsourced"]:
            suggestions.append(
                {
                    "kind": "investigate",
                    "job": job,
                    "part": part,
                    "qty": row["unsourced"],
                    "need": need,
                }
            )
            for bid in current.evidence["offers"]:
                if (
                    bid["part"] == part
                    and not bid["reason"]
                    and bid["id"] not in used_offers
                ):
                    test_option(
                        row,
                        {"type": "source", "offer": bid["id"], "qty": row["unsourced"]},
                        supplier=bid["supplier"],
                        unit=bid["unit"],
                        usable=bid["first_usable"][:10],
                    )
    selected_routes = {x["job"] for x in current.evidence["routing"]}
    for task in current.evidence["production"]:
        key = task["job"]
        if task["status"] not in ("late", "beyond_horizon") or key in selected_routes:
            continue
        for route in current.evidence["routes"]:
            if route["job"] == key and not route["reason"]:
                test_option(
                    {"job": key, "part": "", "need": task["due"]},
                    {"type": "route", "route": route["id"]},
                    route=route["id"],
                    resource=route["resource"],
                )
    current.evidence["evaluated_options"] = trials
    current.evidence["omitted_options"] = omitted
    order = {
        "effective": 0,
        "partial": 1,
        "capacity": 3,
        "none": 4,
        "displaces": 5,
        "blocked": 6,
    }

    # A ranked review queue, never an automatic award. Do not add unlike part units.
    def rank(item):
        effect = item.get("effect", {})
        tier = order.get(item.get("outcome"), 2)
        if (
            item.get("also_for")
            and item.get("outcome") == "partial"
            and effect["restored_jobs"]
        ):
            # Same number of recovered jobs? Prefer helping the earlier need too.
            if not any(
                t["job"] in effect["restored_jobs"] for t in effect["production_limits"]
            ):
                tier = order["effective"]
        return (
            tier,
            -len(effect.get("production_restored", [])),
            -len(effect.get("restored_jobs", [])),
            item["need"],
            item["job"],
            item["part"],
            -item.get("gain", 0),
            item["kind"] == "source",
            item.get("excess", 0),
            item.get("cost_minor", 0),
        )

    return sorted(suggestions, key=rank)


def _restorations(effect):
    return {("material", job) for job in effect["restored_jobs"]} | {
        ("production", job) for job in effect["production_restored"]
    }


def _combinations(snapshot, selected, current, actions):
    """Keep a pair only if it recovers more than each member with no transferred harm."""
    distinct = {}
    for entry in actions:
        if "proposal" in entry:
            distinct.setdefault(encode(entry["proposal"]), entry)
    choices = list(distinct.values())
    total = len(choices) * (len(choices) - 1) // 2
    attempts = 0
    options = []
    limit = (
        0
        if len(selected) > 98
        else min(12, max(1, 50000 // max(len(current.result["after"]), 1)))
    )
    for a, b in combinations(choices, 2):
        if attempts >= limit:
            break
        proposals = [a["proposal"], b["proposal"]]
        attempts += 1
        try:
            candidate = evaluate(snapshot, selected + proposals)
        except ValueError:
            continue
        effect = _effect(current, candidate)
        recovered = _restorations(effect)
        if (
            effect["losses"]
            or effect["later_slots"]
            or not all(recovered > _restorations(x["effect"]) for x in (a, b))
        ):
            continue
        # A single safer action with all the same recoveries makes this pair redundant.
        if any(
            recovered <= _restorations(x["effect"])
            and not x["effect"]["losses"]
            and not x["effect"]["later_slots"]
            for x in choices
        ):
            continue
        options.append(
            {
                "proposals": proposals,
                "effect": effect,
                "single_restorations": [
                    {
                        "jobs": x["effect"]["restored_jobs"],
                        "production": x["effect"]["production_restored"],
                    }
                    for x in (a, b)
                ],
            }
        )
    current.evidence["evaluated_pairs"] = attempts
    current.evidence["omitted_pairs"] = total - attempts

    def score(row):
        effect = row["effect"]
        return (
            -len(effect["production_restored"]),
            -len(effect["restored_jobs"]),
            sum(x["type"] == "source" for x in row["proposals"]),
            effect["cost_minor"] is None,
            effect["cost_minor"] or 0,
        )

    return sorted(options, key=score)


def analyze(snapshot: Snapshot) -> dict:
    """Return the initial review. Caller inputs and orders remain unchanged."""
    return preview(snapshot, snapshot.basis, [])


def preview(snapshot: Snapshot, basis: str, actions: list) -> dict:
    """Apply a reversible scenario to the specific captured evidence that was reviewed."""
    snapshot.check(basis)
    objects(actions, "scenario")
    selected = deepcopy(actions)
    base = evaluate(snapshot, [])
    trial = evaluate(snapshot, selected) if selected else base
    jobs = {j["id"]: j for j in trial.plan["jobs"]}
    # A hypothetical supply move must never rewrite the historical plan.
    result = {**trial.result, "before": base.result["before"]}
    if selected:
        result["risks"] = changes_in_coverage(
            list(jobs.values()), result["before"], result["after"]
        )
    document = snapshot.document
    records = document.get("records", {})
    projection = project(result)
    open_ids = {r["id"] for r in document["plan"]["receipts"]}
    projection["late_lines"] = [
        x for x in projection["late_lines"] if x["receipt"] in open_ids
    ]
    recommendations = _candidates(snapshot, selected, trial, base)
    bundles = _combinations(snapshot, selected, trial, recommendations)
    return {
        "schema": REVIEW,
        "basis": snapshot.basis,
        "policy": RULES,
        "scenario_id": digest(encode([basis, selected])),
        "scenario": selected,
        "mapping": document.get("mapping", "direct/1"),
        "sources": document.get("sources", {}),
        "records": records,
        "jobs": list(jobs.values()),
        "stock": document["plan"]["stock"],
        "receipts": document["plan"]["receipts"],
        **projection,
        "before": result["before"],
        "after": result["after"],
        "proposed": base.result["after"],
        "evidence": trial.evidence,
        "findings": _findings(result, jobs, trial.evidence.get("sequence")),
        "proposed_findings": _findings(base.result, jobs),
        "requirements": trace_requirements(document, trial.evidence, result),
        "exposure": exposure(document, base, trial),
        "traces": [
            _path_records(trial.plan, records, jobs, c) for c in result["changes"]
        ],
        "effect": _effect(base, trial),
        "proposed_production": base.evidence["production"],
        "actions": recommendations,
        "combinations": bundles,
    }
