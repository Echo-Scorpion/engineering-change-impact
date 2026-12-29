"""Explicit substitution approvals and quantity-bounded purchasing hypotheses."""

from collections import Counter

from prototype.review import label, require, units

from .receiving import next_release, local_time
from .validation import as_day, by_id, fields, objects, positive


def eligibility(rule, context, day):
    require(type(rule["approved"]) is bool, f"Confirm approval for {rule['id']}")
    start = as_day(rule["start"])
    end = as_day(rule["until"]) if "until" in rule else None
    require(end is None or start < end, f"Check the validity dates for {rule['id']}")
    label(rule["plant"])
    if not rule["approved"]:
        return "Not approved"
    if context["plant"] != rule["plant"]:
        return "Different plant"
    if as_day(day) < start or end and as_day(day) >= end:
        return "Outside the effective window"
    return ""


def _occurrence(plan, job, rule, count):
    """Only the specified revision and slot path can consume this approval."""
    slots = rule["slots"]
    require(isinstance(slots, list) and slots, "Approval needs a nonempty slot path")
    parent = job["after"]
    for slot in slots:
        label(slot)
        edge = plan["assemblies"].get(parent, {}).get(slot)
        if edge is None:
            return 0
        parent, factor = edge
        count *= factor
    return count if parent == rule["part"] else 0


def substitutions(plan, context, evidence, actions):
    approvals = by_id(context.get("substitutes", []), "substitution approval")
    jobs = by_id(plan["jobs"], "job")
    affected = {e["job"]: e["adopt"] or e["keep"] for e in evidence["effectivity"]}
    balances, substitutions = Counter(), []
    for rule in approvals.values():
        fields(
            rule,
            "id job revision slots part alternative replace with plant approved start",
            "until cost_minor",
            where="substitution",
        )
        if "cost_minor" in rule:
            require("currency" in context, "Specify currency for substitution costs")
            units(rule["cost_minor"])
        for name in ("job", "revision", "part", "alternative"):
            label(rule[name])
        job = jobs.get(rule["job"])
        require(job is not None, f"Unknown job on {rule['id']}")
        require(
            rule["part"] in plan["stock"]
            and rule["alternative"] in plan["stock"]
            and rule["part"] != rule["alternative"],
            "Check original and substitute part IDs",
        )
        positive(rule["replace"])
        positive(rule["with"])
        reason = eligibility(rule, context, job["need"])
        eligible = _occurrence(plan, job, rule, affected.get(job["id"], job["qty"]))
        if rule["revision"] != job["after"] or not eligible:
            reason = "Different revision or occurrence"
        rule["reason"], rule["eligible_qty"] = reason, eligible if not reason else 0

    for action in actions:
        fields(action, "type approval qty", where="substitution scenario")
        label(action["approval"])
        rule = approvals.get(action["approval"])
        require(rule is not None, "Unknown substitution approval")
        require(not rule["reason"], f"Substitution unavailable. {rule['reason']}")
        qty = positive(action["qty"])
        require(
            qty % rule["replace"] == 0, "Substitution must use whole approved groups"
        )
        key = rule["job"], tuple(rule["slots"])
        balances[key] += qty
        require(
            balances[key] <= rule["eligible_qty"],
            "Substitution exceeds this occurrence",
        )
        cost = (
            rule["cost_minor"] * (qty // rule["replace"])
            if "cost_minor" in rule
            else None
        )
        substitutions.append(
            {
                **rule,
                "qty": qty,
                "increment_minor": cost,
                "replacement_qty": qty // rule["replace"] * rule["with"],
            }
        )
    for rule in approvals.values():
        used = balances[rule["job"], tuple(rule["slots"])]
        rule["remaining"] = max(0, rule["eligible_qty"] - used)
    evidence["substitutes"] = list(approvals.values())
    evidence["substitutions"] = substitutions
    return substitutions


def quotations(plan, context, evidence):
    conversions = {}
    for row in objects(context.get("conversions", []), "conversions"):
        fields(row, "part unit pieces", where="stock conversion")
        label(row["part"])
        label(row["unit"])
        key = row["part"], row["unit"]
        require(
            key not in conversions and key[0] in plan["stock"],
            "Require one unambiguous mapping per part and purchase unit",
        )
        conversions[key] = positive(row["pieces"])
    quotes = by_id(context.get("offers", []), "offer")
    if quotes:
        require(
            "calendar" in context and "currency" in context,
            "Supply a working calendar and currency before comparing supplier offers",
        )
    for bid in quotes.values():
        fields(
            bid,
            "id supplier part unit minimum multiple max_packs price_minor approved "
            "plant start arrival lead_days",
            "until reliability_bp",
            where="supplier offer",
        )
        label(bid["supplier"])
        label(bid["unit"])
        label(bid["part"])
        for key in ("minimum", "multiple", "max_packs"):
            positive(bid[key])
        units(bid["price_minor"])
        units(bid["lead_days"])
        if "reliability_bp" in bid:
            units(bid["reliability_bp"])
            require(bid["reliability_bp"] <= 10000, "Supplier reliability exceeds 100%")
        reason = eligibility(bid, context, context["as_of"])
        arrival = local_time(bid["arrival"])
        if (arrival.date() - as_day(context["as_of"])).days < bid[
            "lead_days"
        ] or arrival < local_time(evidence["observed_at"]):
            reason = "Quoted arrival violates lead time"
        size = conversions.get((bid["part"], bid["unit"]))
        if not size:
            reason = "Missing part-specific pack conversion"
        bid.update(reason=reason, pack_size=size)
    evidence["offers"] = list(quotes.values())
    return quotes


def forecast_offers(offers, context, evidence):
    """Each unselected offer is an alternative after the booked inspections."""
    for bid in offers.values():
        if "first_usable" not in bid:
            arrival = local_time(bid["arrival"])
            bid["first_usable"] = next_release(context, evidence, arrival).isoformat(
                timespec="minutes"
            )


def _up(n, d):
    return (n + d - 1) // d


def source_line(action, offers, result, plan, evidence, context):
    fields(action, "type offer qty", where="source scenario")
    label(action["offer"])
    bid = offers.get(action["offer"])
    require(bid is not None, "Unknown supplier offer")
    require(not bid["reason"], f"Offer unavailable. {bid['reason']}")
    require(
        not any(x["id"] == bid["id"] for x in evidence["sourcing"]),
        "Use each quote once per scenario",
    )
    qty = positive(action["qty"])
    part = bid["part"]
    net = sum(r["unsourced"] for r in result["after"] if r["part"] == part)
    require(
        qty <= net,
        f"Only {net} {part} lack a source. Do not duplicate existing supply.",
    )
    packs = max(bid["minimum"], _up(qty, bid["pack_size"]))
    packs = _up(packs, bid["multiple"]) * bid["multiple"]
    require(packs <= bid["max_packs"], "Purchase exceeds available supplier capacity")
    pieces = packs * bid["pack_size"]
    key = "Quote " + bid["id"]
    release = next_release(context, evidence, local_time(bid["arrival"]))
    bid["first_usable"] = release.isoformat(timespec="minutes")
    evidence["inspection_available"] = bid["first_usable"]
    require(
        all(row["id"] != key for row in plan["receipts"]),
        "Quote ID collides with receipt",
    )
    evidence["sourcing"].append(
        {
            **bid,
            "requested": qty,
            "net_before": net,
            "packs": packs,
            "pieces": pieces,
            "excess": pieces - qty,
            "cost_minor": packs * bid["price_minor"],
        }
    )
    plan["receipts"].append(
        {"id": key, "part": part, "qty": pieces, "usable": bid["first_usable"][:10]}
    )
    return key
