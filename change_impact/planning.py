"""Apply a hypothetical receipt change to a fresh plan and replay all demand."""

from dataclasses import dataclass

from prototype.review import label, require, units

from .capacity import production
from .evidence import balances
from .options import forecast_offers, quotations, source_line, substitutions
from .policy import calculate, resolve_releases
from .receiving import (
    check_open_dates,
    next_release,
    local_time,
    mark_supply,
    reconcile,
)
from .validation import as_day, fields, objects, positive


@dataclass
class Evaluation:
    plan: dict
    result: dict
    supply: dict
    evidence: dict
    balances: dict


def _moves(plan, actions, received, context, evidence):
    remaining = {line["id"]: line.copy() for line in plan["receipts"]}
    labels = {name: name for name in remaining}
    moved = []
    evidence["moves"] = []
    for i, action in enumerate(actions, 1):
        fields(
            action, "type line qty", "usable arrival premium_minor", where=f"move {i}"
        )
        require(
            ("usable" in action) != ("arrival" in action),
            "Specify either first use or arrival",
        )
        uses_arrival = "arrival" in action
        if uses_arrival:
            require(
                "calendar" in context,
                "A new arrival needs receiving and inspection hours",
            )
            arrival = local_time(action["arrival"])
            require(
                arrival >= local_time(evidence["observed_at"]),
                "Cannot move into the past",
            )
            release = next_release(context, evidence, arrival)
            usable = release.date().isoformat()
        else:
            usable = action["usable"]
        if "premium_minor" in action:
            require("currency" in context, "Specify the currency of the premium")
            units(action["premium_minor"])
        key = action["line"]
        label(key)
        require(key in remaining, f"No open line {key!r}")
        require(key not in received, f"{key} has arrived. Check inspection instead.")
        line = remaining[key]
        qty = positive(action["qty"])
        require(qty <= line["qty"], f"Move exceeds remaining quantity on {key}")
        require(
            as_day(usable) < as_day(line["usable"]),
            f"New usable date must precede {line['usable']} for {key}",
        )
        if context:
            require(usable >= context["as_of"], "Cannot expedite into the past")
        facts = {**action, "usable": usable, "original_usable": line["usable"]}
        if "calendar" in context:
            if not uses_arrival:
                release = next_release(
                    context, evidence, local_time(evidence["observed_at"])
                )
                require(
                    usable >= release.date().isoformat(),
                    f"Receiving and inspection cannot finish before {release.date()} on this calendar.",
                )
            evidence["inspection_available"] = release.isoformat(timespec="minutes")
            facts["earliest_clearance"] = release.isoformat(timespec="minutes")
        evidence["moves"].append(facts)
        line["qty"] -= qty
        # Keep the true line ID when the entire line moves together.
        name = key
        if line["qty"] or any(x["id"] == name for x in moved):
            name = f"{key} [split {i}]"
            while name in labels:
                name += "+"
        labels[name] = key
        moved.append({**line, "id": name, "qty": qty, "usable": usable})
    plan["receipts"] = [row for row in remaining.values() if row["qty"]] + moved
    return remaining, labels, {line["id"] for line in moved}


def evaluate(snapshot, actions):
    """A new copy and a new allocation pool for each evaluation."""
    document = snapshot.document
    context = document.get("context", {})
    if context:
        fields(
            context,
            "plant as_of",
            "effectivity reservations configuration captured_at "
            "calendar orders stock_includes_arrivals currency substitutes offers conversions "
            "operations resources routes",
            where="context",
        )
        label(context["plant"])
        as_day(context["as_of"])
        if "configuration" in context:
            label(context["configuration"])
        if "currency" in context:
            value = context["currency"]
            require(
                isinstance(value, str)
                and len(value) == 3
                and value.isascii()
                and value.isalpha()
                and value.isupper(),
                "Use a three-letter currency code",
            )
    # Keep the original stock and open quantities available for reconciliation
    # even after receiving evidence has split them into dated supplies.
    original = document["plan"]
    plan = {
        **original,
        "jobs": [job.copy() for job in original["jobs"]],
        "stock": {part: row.copy() for part, row in original["stock"].items()},
        "receipts": list(original["receipts"]),
    }
    objects(actions, "scenario")
    require(len(actions) <= 100, "Split this review into at most 100 changes")
    evidence = {
        k: context[k]
        for k in ("plant", "as_of", "configuration", "currency")
        if k in context
    }
    groups = {
        k: [] for k in ("move", "source", "substitute", "sequence", "route", "slots")
    }
    for action in actions:
        label(action.get("type"))
        require(action["type"] in groups, f"Unknown action {action['type']!r}")
        groups[action["type"]].append(action)
    if groups["sequence"]:
        require(len(groups["sequence"]) == 1, "Choose one priority order")
        change = groups["sequence"][0]
        fields(change, "type order", where="sequence")
        order = change["order"]
        require(
            isinstance(order, list)
            and all(isinstance(x, str) for x in order)
            and sorted(order) == sorted(j["id"] for j in plan["jobs"]),
            "Sequence must list every job exactly once",
        )
        evidence["sequence"] = order.copy()
    evidence["effectivity"] = resolve_releases(plan, context)
    received = reconcile(plan, context, evidence)
    pending_until = evidence.get("inspection_available")
    remaining, aliases, assumed = _moves(
        plan, groups["move"], received, context, evidence
    )
    replacements = substitutions(plan, context, evidence, groups["substitute"])
    offers = quotations(plan, context, evidence)
    result = calculate(plan, context, evidence, replacements)
    evidence["sourcing"] = []
    for action in groups["source"]:
        key = source_line(action, offers, result, plan, evidence, context)
        assumed.add(key)
        aliases[key] = key
        result = calculate(plan, context, evidence, replacements)
    forecast_offers(offers, context, evidence)
    check_open_dates(plan, context, evidence, received, pending_until)
    known_cost = sum(x["cost_minor"] for x in evidence["sourcing"])
    monetary = all("premium_minor" in x for x in groups["move"]) and all(
        r["increment_minor"] is not None for r in replacements
    )
    known_cost += sum(r["increment_minor"] or 0 for r in replacements)
    evidence["cost_minor"] = (
        known_cost + sum(x["premium_minor"] for x in groups["move"])
        if monetary
        else None
    )
    for side in ("before", "after"):
        mark_supply(result[side], aliases, received, assumed)
    require(len(groups["slots"]) <= 1, "Provide one proposed schedule")
    evidence["production"] = production(
        plan,
        context,
        evidence,
        result["after"],
        hypothetical=bool(actions),
        routes=groups["route"],
        slots=next(iter(groups["slots"]), None),
    )
    for route in evidence["routing"]:
        if evidence["cost_minor"] is not None and "cost_minor" in route:
            evidence["cost_minor"] += route["cost_minor"]
        else:
            evidence["cost_minor"] = None
    unused = balances(document, evidence, result["after"])
    return Evaluation(plan, result, remaining, evidence, unused)
