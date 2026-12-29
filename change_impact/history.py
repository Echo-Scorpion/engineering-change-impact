"""Explain how two independently validated snapshots differ. No old advice is reused."""

from prototype.review import require

from .analysis import compare_coverage
from .planning import evaluate
from .snapshot import RULES, Snapshot


def _sections(snapshot):
    sections = {}
    for name, value in snapshot.document.items():
        if name in ("context", "plan"):
            sections.update({name + "." + key: field for key, field in value.items()})
        else:
            sections[name] = value
    return sections


def compare(previous: Snapshot, current: Snapshot) -> dict:
    """Compare two proposed plans under the current policy with exact ID matching."""
    first, last = evaluate(previous, []), evaluate(current, [])
    old, new = _sections(previous), _sections(current)
    start, end = old.get("context.as_of"), new.get("context.as_of")
    require(not (start and end and start > end), "Select the earlier snapshot first")
    # A recorded arrival or clearance puts a lower bound on the time of the
    # older export. Only an explicit capture gives the new one an upper bound.
    lower = first.evidence.get("observed_at")
    cutoff = new.get("context.captured_at")
    require(
        not (lower and cutoff and lower > cutoff),
        "Select the earlier snapshot first. Its evidence is later than this capture.",
    )
    require(
        not (
            old.get("context.plant")
            and new.get("context.plant")
            and old["context.plant"] != new["context.plant"]
        ),
        "Choose snapshots for the same plant",
    )
    releases = []

    def by_job(evaluation):
        return {r["job"]: r for r in evaluation.evidence["effectivity"]}

    a, b = by_job(first), by_job(last)
    for key in sorted(a.keys() | b.keys()):
        if a.get(key) != b.get(key):
            releases.append({"job": key, "previous": a.get(key), "current": b.get(key)})
    return {
        "schema": "change-impact.comparison/2",
        "policy": RULES,
        "previous_basis": previous.basis,
        "current_basis": current.basis,
        "previous_date": start,
        "current_date": end,
        "superseded": previous.basis != current.basis,
        "changed": sorted(
            k for k in old.keys() | new.keys() if old.get(k) != new.get(k)
        ),
        "releases": releases,
        "coverage": compare_coverage(first.result["after"], last.result["after"]),
        "previous_production": first.evidence["production"],
        "current_production": last.evidence["production"],
    }
