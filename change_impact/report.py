"""A detached, printable case sheet. Only escaped text from reviewed evidence is embedded."""

from html import escape
from importlib.resources import files

from prototype.review import require


def h(value):
    return escape(str(value))


def _value(cell):
    return f"{cell['qty']} {h(cell['part'])}" if cell else "Absent"


def _count(row):
    if not row:
        return "—"
    return f"{row['on_time']} of {row['required']}"


def _index(review, side):
    return {(r["job"], r["part"]): r for r in review[side]}


def _record(review, table, key):
    row = review["records"].get(table, {}).get(key)
    return f"{table}.csv · {row}" if row else f"{table} · {h(key)}"


def _path_table(review, job, part):
    paths = []
    for change, trace in zip(review["changes"], review["traces"], strict=True):
        if change["job"] != job and all(
            change[x] is None or change[x]["part"] != part for x in ("before", "after")
        ):
            continue
        references = []
        for side in ("before", "after"):
            references.append(
                " / ".join(
                    str(x) if isinstance(x, int) else h(x["parent"])
                    for x in trace[side]
                )
                or "—"
            )
        table = "assemblies.csv" if review["records"] else "Revisions"
        paths.append(
            f"<tr><td>{h(change['job'])}</td><td>{' / '.join(map(h, change['slots']))}</td>"
            f"<td>{_value(change['before'])} → {_value(change['after'])}</td>"
            f"<td>{table} · {' → '.join(references)}</td></tr>"
        )
    if not paths:
        return (
            "<p>No changed position for this requirement. Check existing coverage.</p>"
        )
    return (
        "<table><thead><tr><th>Job</th><th>Occurrence</th><th>Before → proposed</th>"
        "<th>Source path</th></tr></thead><tbody>"
        + "".join(paths[:4])
        + "</tbody></table>"
        + _overflow(paths, 4)
    )


def _overflow(rows, limit):
    return (
        f"<p>{len(rows) - limit} further rows in the full review.</p>"
        if len(rows) > limit
        else ""
    )


def _action(entry):
    label = entry["kind"]
    if label == "move":
        text = (
            f"Check whether {entry['qty']} on {h(entry['line'])} can be ready by "
            f"{h(entry['need'])} instead of {h(entry['usable'])}."
        )
    elif label == "inspect":
        return (
            f"Check inspection for {h(entry['arrival'])} on {h(entry['line'])}. "
            f"Forecast use on {h(entry['usable'])}."
        )
    elif label == "substitute":
        text = (
            f"Consider {entry['replacement_qty']} {h(entry['alternative'])} "
            f"on job {h(entry['target_job'])} via {h(entry['proposal']['approval'])}."
        )
    elif label == "source":
        text = (
            f"Compare {h(entry['supplier'])} for {entry['qty']} without a source. "
            f"{entry['packs']} {'pack' if entry['packs'] == 1 else 'packs'}, "
            f"{entry['excess']} extra pieces. Estimated usable {h(entry['usable'])}."
        )
    elif label == "route":
        text = f"Check alternate route {h(entry['route'])}."
    elif label == "replan":
        return f"Check readiness and scheduling for {h(entry['line'])}."
    else:
        return f"Investigate supply only for {entry['qty']} units without a source."
    outcome = {
        "effective": "",
        "partial": "",
        "capacity": "The operation is still constrained.",
        "none": f"No on-time gain for job {h(entry['job'])}.",
        "displaces": "Other demand or slots lose coverage.",
    }
    return " ".join(
        filter(
            None,
            [
                text,
                outcome.get(entry.get("outcome"), "Review further evidence."),
                _result_text(entry["effect"]),
            ],
        )
    )


def _job_names(keys, label="job"):
    names = list(map(h, keys))
    if len(names) == 1:
        return label + " " + names[0]
    return label + "s " + ", ".join(names[:-1]) + " and " + names[-1]


def _result_text(effect):
    facts = []
    if restored := effect["restored_jobs"]:
        facts.append(f"This restores coverage for {_job_names(restored)}.")
    if left := effect["remaining_jobs"]:
        verb = " remains" if len(left) == 1 else " remain"
        short = [d for d in effect["differences"] if d["short_after"]]
        amount = ""
        if len(left) == len(short) == 1:
            amount = f" by {short[0]['short_after']} {h(short[0]['part'])}"
        facts.append(_job_names(left, "Job") + verb + " short" + amount + ".")
    if work := effect["production_restored"]:
        facts.append(f"Conditional production slot restored for {_job_names(work)}.")
    return " ".join(facts)


def _step(action):
    if action["type"] == "move":
        return f"{action['qty']} on {h(action['line'])} usable {h(action['usable'])}"
    if action["type"] == "substitute":
        return f"replace {action['qty']} via {h(action['approval'])}"
    if action["type"] == "source":
        return f"request {action['qty']} via quote {h(action['offer'])}"
    return f"route {h(action['route'])}"


def _decision(review, job, part, row):
    actions = [
        x
        for x in review["actions"]
        if (x["job"] == job and x["part"] in (part, ""))
        or (x["part"] == part and job in x.get("also_for", []))
    ]
    valid = [
        x
        for x in actions
        if x.get("outcome") in ("effective", "partial", "capacity", None)
        or job in x.get("also_for", [])
    ]
    lines = []
    if review["scenario"]:
        effect = review["effect"]
        if restored := effect["restored_jobs"]:
            lines.append(f"Material coverage restored for {_job_names(restored)}.")
        if left := effect["remaining_jobs"]:
            lines.append(f"Material still short for {_job_names(left)}.")
        harm = {r["job"] for r in effect["losses"]} | set(effect["later_slots"])
        if harm:
            lines.append(
                "Check displaced work on " + ", ".join(map(h, sorted(harm))) + "."
            )
            delays = [
                f"Job {h(loss['job'])} · {h(loss['part'])} · {delay['qty']} delayed "
                f"from {h(delay['from'])} to {h(delay['to'])}."
                for loss in effect["losses"]
                for delay in loss["delayed_supply"]
            ]
            lines.extend(delays[:2])
            if len(delays) > 2:
                lines.append(f"{len(delays) - 2} additional delays in the full review.")
        earlier = [
            f"Job {h(row['job'])} · {h(row['part'])} · {change['qty']} earlier "
            f"from {h(change['from'])} to {h(change['to'])}, still late."
            for row in effect["differences"]
            for change in row["earlier_supply"]
        ]
        lines.extend(earlier[:2])
        if len(earlier) > 2:
            lines.append(f"{len(earlier) - 2} additional advances in the full review.")
    pair = next(
        (
            option
            for option in review["combinations"]
            if job in option["effect"]["restored_jobs"]
            or job in option["effect"]["production_restored"]
        ),
        None,
    )
    if pair:
        steps = " and ".join(_step(a) for a in pair["proposals"])
        lines.append(f"Together, test {steps}. " + _result_text(pair["effect"]))
    shown = valid[: 1 if pair else 2]
    if (
        len(shown) == 2
        and all(x["kind"] == "move" for x in shown)
        and shown[0]["line"] == shown[1]["line"]
        and shown[0]["need"] != shown[1]["need"]
    ):
        lines.append("Compare these dates separately for the same receipt.")
    lines.extend(_action(item) for item in shown)
    if row and row["late"] and not row["unsourced"]:
        lines.append(
            "The late quantity is already sourced. No additional purchase is indicated for this requirement."
        )
    if not valid and not pair:
        if row and row["late"] + row["unsourced"]:
            lines.append(
                "No verified recovery here. Review the whole plan before changing supply."
            )
        elif row and row["confirmation_gap"]:
            lines.append(
                "No material shortage for this requirement under the dates shown. Confirm forecast availability."
            )
        else:
            lines.append(
                "No material shortage on this row. Confirm revision applicability."
            )
    return " ".join(lines)


def _explain(review, job, part, jobs):
    old = _index(review, "before")
    proposed = _index(review, "proposed")
    risk = next(
        (
            x
            for x in review["proposed_findings"]
            if x["job"] == job and x["part"] == part
        ),
        {},
    )
    facts = []
    relevant = {job}
    for driver in risk.get("drivers", []):
        name = driver["job"]
        relevant.add(name)
        key = (name, part)
        value = proposed.get(key, {})
        used = sum(
            a["qty"]
            for a in value.get("allocations", [])
            if a["kind"] in ("stock", "cleared", "protected")
        )
        facts.append(
            f"Job {h(name)} changes from {old.get(key, {}).get('required', 0)} to "
            f"{value.get('required', 0)} {h(part)} and uses {used} from stock."
        )
    if not facts:
        changes = [c for c in review["changes"] if c["job"] == job]
        if changes:
            facts.append(
                f"Job {h(job)} has {len(changes)} changed positions. "
                "Review both the path and the total."
            )
    for row in review["evidence"]["effectivity"]:
        if row["job"] not in relevant:
            continue
        text = (
            f"{h(row['release'])} · Job {h(row['job'])} · "
            f"{row['adopt']} adopt {h(row['revision'])}, "
            f"{row['keep']} keep {h(jobs[row['job']]['before'])}."
        )
        if row.get("serials"):
            text += (
                f" Adopted serials {h(', '.join(row['applicable_serials']) or 'none')}."
            )
            text += f" Retained serials {h(', '.join(row['kept_serials']) or 'none')}."
        facts.append(text)
    for row in review["evidence"].get("reservations", []):
        if row["part"] == part:
            facts.append(f"{row['qty']} protected for job {h(row['job'])}.")
    if not facts:
        return ""
    return (
        '<div class="explanation">'
        + " ".join(facts[:5])
        + _overflow(facts, 5)
        + "</div>"
    )


def _currency(amount, currency):
    raw = abs(amount)
    return f"{h(currency)} {'−' if amount < 0 else ''}{raw // 100}.{raw % 100:02d}"


def _scenario(review):
    if not review["scenario"]:
        return ""
    evidence = review["evidence"]
    facts = []
    for move in evidence["moves"]:
        facts.append(f"{h(move['line'])} · {move['qty']} usable {h(move['usable'])}")
    for change in evidence["substitutions"]:
        facts.append(
            f"{h(change['id'])} · replace {change['qty']} {h(change['part'])} "
            f"with {change['replacement_qty']} {h(change['alternative'])} on {h(change['job'])}"
        )
    for quote in evidence["sourcing"]:
        facts.append(
            f"{h(quote['id'])} · {quote['packs']} packs, {quote['excess']} extra pieces"
        )
    for route in evidence["routing"]:
        facts.append(f"Route {h(route['id'])} on job {h(route['job'])}")
    if "provider" in evidence:
        facts.append(f"Proposed days from {h(evidence['provider'])}")
    currency = evidence.get("currency")
    effect = review["effect"]
    if currency and effect["cost_minor"] is not None:
        facts.append("Incremental cost " + _currency(effect["cost_minor"], currency))
        if effect["net_avoided_minor"] is not None:
            facts.append(
                "Modeled net benefit "
                + _currency(effect["net_avoided_minor"], currency)
            )
    elif effect["cost_minor"] is None:
        facts.append("Incremental cost unconfirmed")
    return "<p>" + " · ".join(facts[:6]) + "</p>" + _overflow(facts, 6) if facts else ""


def render(review, job=None, part=None):
    """Render a selected review row, or the first current exception, as a static document."""
    old, proposed, new = (
        _index(review, side) for side in ("before", "proposed", "after")
    )
    all_keys = list(dict.fromkeys([*new, *proposed, *old]))
    active = [k for k in new if new[k]["late"] + new[k]["unsourced"]]
    key = next(
        (
            k
            for k in active + all_keys
            if (job is None or job == k[0]) and (part is None or part == k[1])
        ),
        None,
    )
    require(key is not None, "Select a job and part present in this review")
    job, part = key
    row = new.get(key)
    jobs = {j["id"]: j for j in review["jobs"]}
    splits = {
        r["job"]: r
        for r in review["evidence"]["effectivity"]
        if r["adopt"] and r["keep"]
    }
    rows = []
    selected = [k for k in all_keys if k[1] == part]
    if selected.index(key) >= 6:
        selected.remove(key)
        selected.insert(0, key)
    for pair in selected:
        j = jobs[pair[0]]
        data = new.get(pair, {})
        highlight = ' class="selected"' if key == pair else ""
        split = splits.get(pair[0])
        revision = (
            f"{split['adopt']} × {h(j['after'])} · {split['keep']} × {h(j['before'])}"
            if split
            else f"{h(j['before'])} → {h(j['after'])}"
        )
        rows.append(
            f"<tr{highlight}><td>{h(j['id'])} · {h(j['need'])}</td>"
            f"<td>{revision}</td><td>{_count(old.get(pair))}</td>"
            f"<td>{_count(proposed.get(pair))}</td><td>{_count(data)}</td>"
            f"<td>{data.get('late', 0)} / {data.get('unsourced', 0)}</td></tr>"
        )
    context = review["evidence"]
    balance = review["stock"][part]
    stock = (
        f"{balance['on_hand']} physical · {balance['held']} held · "
        f"{balance['on_hand'] - balance['held']} unheld"
    )
    refs = [_record(review, "jobs", job), _record(review, "stock", part)]
    supply = []
    for use in (row or {}).get("allocations", []):
        value = use["receipt"]
        if (
            value
            and use["kind"] in ("scheduled", "scenario")
            and any(v["id"] == value for v in review["receipts"])
        ):
            refs.append(_record(review, "receipts", value))
        if value:
            supply.append(
                f"{h(value)} · {use['qty']} {h(use['kind'])} · {h(use['usable'])}"
            )
        else:
            supply.append(f"{use['qty']} {h(use['kind'])}")
    slots = [t for t in context["production"] if t["job"] == job]
    capacity = "Capacity and kit readiness unverified."
    if slots:
        t = slots[0]
        capacity = (
            f"{h(t['resource'])} · {h(t['first_slot'] or 'No slot')} · "
            f"{h(t['status'].replace('_', ' '))} · kit {h(t['kit'])}."
        )
    label = "Scenario" if review["scenario"] else "Proposed plan"
    short = (row or {}).get("late", 0) + (row or {}).get("unsourced", 0)
    heading = f"{short} short" if short else "No material shortage"
    priority = (
        "Scenario order " + " → ".join(map(h, context["sequence"]))
        if context.get("sequence")
        else "Earliest need, then job ID"
    )
    detail = f"{h(job)} · {h(part)}"
    path_table = _path_table(review, job, part)
    css = (
        files("change_impact").joinpath("web", "report.css").read_text(encoding="utf-8")
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Job {detail} · case sheet</title><style>{css}</style>
<body><article class="sheet">
<header>Build change review &nbsp; / &nbsp; {label}<span>Snapshot · read only</span></header>
<h1>Job {detail} · {heading}</h1>
<p class="lead">{_decision(review, job, part, row)}</p>
<p>Need {h(jobs[job]["need"])} · {stock} · {h(context.get("plant", "Plant unspecified"))}
 · {h(context.get("as_of", "No capture date"))}</p>
<h2>01 &nbsp; / &nbsp; Engineering positions</h2>{path_table}
{_explain(review, job, part, jobs)}
<h2>02 &nbsp; / &nbsp; {h(part)} on the need date</h2>
<table><thead><tr><th>Job · need</th><th>Revision</th><th>Original</th><th>Proposed</th>
<th>Review</th><th>Late / no source</th></tr></thead><tbody>{"".join(rows[:6])}</tbody></table>
{_overflow(rows, 6)}
<p>{h(part)} only. A scheduled or forecast piece still needs confirmation.</p>
<h2>03 &nbsp; / &nbsp; Evidence for job {h(job)}</h2>
{_scenario(review)}
<p>{" &nbsp; · &nbsp; ".join(supply) or "No assigned supply."}</p>
<p>{" &nbsp; / &nbsp; ".join(dict.fromkeys(refs))}</p>
<p>{capacity} {priority}. Protected stock stays assigned.</p>
<aside>Confirm revision, supplier and inspection evidence before acting. This sheet cannot
change an order. Recheck the saved review against the current export.</aside>
<footer>{h(review["mapping"])} &nbsp; / &nbsp; {h(review["policy"])}
<br>Basis &nbsp; {h(review["basis"])}<br>Review &nbsp; {h(review["scenario_id"])}</footer>
</article></body></html>"""
