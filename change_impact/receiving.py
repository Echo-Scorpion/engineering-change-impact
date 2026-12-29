"""Plant-local working time and a bounded, reconciled receipt ledger."""

from collections import Counter
from datetime import datetime, time, timedelta

from prototype.review import label, require, units

from .validation import as_day, by_id, fields, positive


def local_time(value):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"Expected a plant-local YYYY-MM-DDTHH:MM timestamp, got {value!r}"
        ) from None
    require(
        parsed.tzinfo is None and parsed.isoformat(timespec="minutes") == value,
        "Supply a plant-local date and time to the minute",
    )
    return parsed


def _minute(value):
    try:
        parsed = time.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f"Expected HH:MM, got {value!r}") from None
    require(
        parsed.tzinfo is None and parsed.isoformat(timespec="minutes") == value,
        "Calendar times must use HH:MM",
    )
    return parsed.hour * 60 + parsed.minute


class Calendar:
    """One staffed daytime interval, explicit service duration, local dates only."""

    def __init__(self, data):
        fields(
            data,
            "id weekdays start cutoff end inspection_minutes closed inspection_closed",
            where="working calendar",
        )
        label(data["id"])
        days = data["weekdays"]
        require(
            isinstance(days, list)
            and days
            and all(type(d) is int and 1 <= d <= 7 for d in days),
            "Calendar needs working weekdays (Monday 1 through Sunday 7)",
        )
        self.days = set(days)
        self.start, self.cutoff, self.end = (
            _minute(data[k]) for k in ("start", "cutoff", "end")
        )
        require(
            self.start < self.cutoff <= self.end,
            "Use a daytime shift with a receiving cutoff",
        )
        for name in ("closed", "inspection_closed"):
            require(isinstance(data[name], list), f"{name} must list closed dates")
        self.closed = set(map(as_day, data["closed"]))
        self.no_inspection = set(map(as_day, data["inspection_closed"]))
        self.duration = positive(data["inspection_minutes"])

    def forecast(self, arrival, available=None):
        """A capacity assumption only. Accumulate staffed inspection minutes after receiving."""
        day = arrival.date()
        minute = arrival.hour * 60 + arrival.minute
        needed = self.duration
        received = False
        for _ in range(366):
            if day.isoweekday() in self.days and day not in self.closed:
                minute = max(minute, self.start)
                received |= minute < self.cutoff
                if available and day == available.date():
                    minute = max(minute, available.hour * 60 + available.minute)
                if (
                    received
                    and day not in self.no_inspection
                    and minute < self.end
                    and (not available or day >= available.date())
                ):
                    if needed <= self.end - minute:
                        return datetime.combine(day, time()) + timedelta(
                            minutes=minute + needed
                        )
                    needed -= self.end - minute
            require(
                day.year < 9999 or day.month < 12 or day.day < 31,
                "Calendar date out of range",
            )
            day += timedelta(days=1)
            minute = self.start
        raise ValueError("No inspection completion within 366 calendar days")


def reconcile(plan, context, evidence):
    """Carve arrived units out of the stock balance. Only their remainder is an open PO."""
    if context:
        observed = local_time(context.get("captured_at", context["as_of"] + "T00:00"))
        require(
            observed.date() == as_day(context["as_of"]),
            "captured_at must be on the as_of date",
        )
        evidence["observed_at"] = observed.isoformat(timespec="minutes")
        for row in plan["receipts"]:
            require(
                row["usable"] >= context["as_of"],
                f"Open line {row['id']} has a usable date in the past. "
                "Check for an arrival or revise the outstanding forecast.",
            )
    calendar = Calendar(context["calendar"]) if "calendar" in context else None
    if calendar:
        evidence["calendar"] = context["calendar"]
    if "orders" not in context:
        require(
            "stock_includes_arrivals" not in context,
            "Specify the orders included in stock",
        )
        return {}
    require(
        context.get("stock_includes_arrivals") is True,
        "Confirm stock includes all listed arrivals and holds include uncleared units",
    )
    as_of = as_day(context["as_of"])
    orders = by_id(context["orders"], "order")
    open_lines = by_id(plan["receipts"], "receipt")
    received = {}
    pending = Counter()
    queue = []
    evidence["orders"] = []
    for key, order in orders.items():
        fields(order, "id part qty arrivals", "cancelled", where=f"order {key}")
        part = order["part"]
        label(part)
        require(part in plan["stock"], f"Unknown order part {part!r}")
        cancelled = order.get("cancelled", 0)
        units(cancelled)
        rest = positive(order["qty"]) - cancelled
        arrivals = []
        for event_id, row in by_id(order["arrivals"], "arrival").items():
            fields(row, "id qty arrived", "cleared", where=f"arrival {event_id}")
            require(
                event_id not in received
                and event_id not in open_lines
                and event_id not in orders,
                f"Use unique arrival and purchase line IDs for {event_id}",
            )
            qty = positive(row["qty"])
            rest -= qty
            arrival = local_time(row["arrived"])
            require(
                arrival.date() <= as_of,
                f"Arrival {event_id} is after the snapshot date",
            )
            if "captured_at" in context:
                require(arrival <= observed, f"Arrival {event_id} is after capture")
            observed = max(observed, arrival)
            stock = plan["stock"][part]
            if row.get("cleared") is not None:
                release = local_time(row["cleared"])
                require(
                    arrival <= release and release.date() <= as_of,
                    f"Check the clearance time on {event_id}",
                )
                if "captured_at" in context:
                    require(
                        release <= observed, f"Clearance {event_id} is after capture"
                    )
                observed = max(observed, release)
                # Reintroduce these as dated, confirmed supply, never as undated free stock.
                stock["on_hand"] -= qty
                require(
                    stock["on_hand"] >= stock["held"],
                    f"Cleared arrivals exceed available {part} stock",
                )
                event = {**row, "state": "cleared"}
            else:
                pending[part] += qty
                require(
                    pending[part] <= stock["held"],
                    f"Uncleared {part} exceeds held stock",
                )
                require(
                    calendar is not None,
                    f"Check inspection on {event_id}. No release or calendar.",
                )
                event = {**row, "state": "inspection"}
                queue.append((arrival, event_id, event, part))
            arrivals.append(event)
            received[event_id] = {"kind": event["state"], "order": key}
            if event["state"] == "cleared":
                plan["receipts"].append(
                    {
                        "id": event_id,
                        "part": part,
                        "qty": qty,
                        "usable": release.date().isoformat(),
                    }
                )
        line = open_lines.get(key)
        require(
            rest >= 0
            and (
                (not rest and not line)
                or (line and line["qty"] == rest and line["part"] == part)
            ),
            f"Reconcile order {key}. Ordered less cancelled and received must match open supply ({rest}).",
        )
        evidence["orders"].append({**order, "arrivals": arrivals, "open": rest})
    evidence["observed_at"] = observed.isoformat(timespec="minutes")
    available = None
    for arrival, key, event, part in sorted(queue):
        available = calendar.forecast(arrival, available)
        require(
            available >= observed,
            f"Forecast passed for {key}. Confirm clearance before replanning.",
        )
        event["forecast"] = available.isoformat(timespec="minutes")
        plan["receipts"].append(
            {
                "id": key,
                "part": part,
                "qty": event["qty"],
                "usable": available.date().isoformat(),
            }
        )
    if available:
        evidence["inspection_available"] = available.isoformat(timespec="minutes")
    return received


def next_release(context, evidence, arrival):
    """Reserve pending inspections first, then scenario lines in the stated order."""
    previous = evidence.get("inspection_available")
    gate = local_time(previous) if previous else None
    return Calendar(context["calendar"]).forecast(arrival, gate)


def check_open_dates(plan, context, evidence, received, pending_until):
    """Reject impossible dates even if every outstanding delivery arrived now.

    One inspection is needed per open receipt or split. Earlier deadlines
    get first use of the minutes remaining after actual pending receipts.
    This is a necessary bound, not an arrival or clearance confirmation.
    """
    if "calendar" not in context:
        return
    calendar = Calendar(context["calendar"])
    now = local_time(evidence["observed_at"])
    available = local_time(pending_until) if pending_until else None
    lines = (r for r in plan["receipts"] if r["id"] not in received)
    for line in sorted(lines, key=lambda r: (r["usable"], r["id"])):
        available = calendar.forecast(now, available)
        require(
            available.date() <= as_day(line["usable"]),
            f"Check open receipt {line['id']}. Receiving and inspection cannot finish "
            f"before {available.date()}. Confirm physical clearance or revise open supply.",
        )


def mark_supply(rows, aliases, received, assumed):
    for row in rows:
        confirmed = forecast = 0
        for use in row["allocations"]:
            ref = use["receipt"]
            if ref is None:
                use["kind"] = "protected" if use.get("reserved") else "stock"
            elif ref in received:
                use.update(received[ref])
            elif ref in assumed:
                use["kind"] = "scenario"
            else:
                use["kind"] = "scheduled"
            if ref is not None:
                use["receipt"] = aliases[ref]
            if not use["late"]:
                if use["kind"] in ("inspection", "scenario"):
                    forecast += use["qty"]
                elif use["kind"] != "scheduled":
                    confirmed += use["qty"]
        row["confirmed_on_time"] = confirmed
        row["forecast_on_time"] = forecast
        row["scheduled_on_time"] = row["on_time"] - confirmed - forecast
        row["confirmation_gap"] = row["required"] - confirmed
        row["confidence"] = (
            "insufficient"
            if row["unsourced"]
            else "forecast"
            if confirmed < row["required"]
            else "confirmed"
        )
