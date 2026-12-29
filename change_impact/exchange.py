"""Portable review artifacts. Always recompute a saved decision before displaying it."""

from copy import deepcopy

from prototype.review import require

from .analysis import REVIEW, preview
from .snapshot import Snapshot, StaleReview, encode
from .validation import fields

SCENARIO = "change-impact.scenario/1"


def scenario(review: dict) -> dict:
    """Return a detached, basis-bound list of hypothetical changes."""
    require(
        isinstance(review, dict) and review.get("schema") == REVIEW,
        "Expected a saved review",
    )
    return {
        "schema": SCENARIO,
        "basis": review["basis"],
        "actions": deepcopy(review["scenario"]),
    }


def restore(snapshot: Snapshot, saved: dict) -> dict:
    """A scenario is an input. A saved review also has to reproduce every output."""
    require(isinstance(saved, dict), "Expected a scenario or saved review")
    if saved.get("schema") == SCENARIO:
        fields(saved, "schema basis actions", where="scenario")
        return preview(snapshot, saved["basis"], saved["actions"])
    if saved.get("schema") == "change-impact.review/1":
        raise StaleReview(
            "This decision uses an earlier review policy. Reopen its source for a new review."
        )
    require(saved.get("schema") == REVIEW, "Unsupported review or scenario version")
    calculated = preview(snapshot, saved.get("basis"), saved.get("scenario"))
    require(
        encode(calculated) == encode(saved),
        "Cannot reproduce the saved review. Re-open the original source to review it again.",
    )
    return calculated


def planning_request(snapshot: Snapshot, basis: str, actions: list) -> dict:
    """Expose day-level bounds to an optional planner. Any returned dates need a replay."""
    review = preview(snapshot, basis, actions)
    context = snapshot.document.get("context", {})
    require(
        review["evidence"]["production"],
        "Provide capacity and operations before planning",
    )
    return {
        "schema": "change-impact.planning/1",
        "basis": basis,
        "policy": review["policy"],
        "scenario": review["scenario"],
        "operations": review["evidence"]["production"],
        "resources": context["resources"],
        "jobs": review["jobs"],
        "allocation": review["after"],
        "routes": review["evidence"]["routes"],
    }
