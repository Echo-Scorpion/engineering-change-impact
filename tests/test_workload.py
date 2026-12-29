"""Reproduce the independent cumulative-supply control against the public decision API.

From the repository, run python -B -m unittest discover -s tests -p test_workload.py.
The simulation evaluates timing proxies, never people's purchase decisions or speed.
"""

import json
import unittest
from collections import Counter
from itertools import combinations_with_replacement, product
from pathlib import Path

from change_impact import Snapshot, analyze, preview

ROOT = Path(__file__).resolve().parents[1]
NEED = {"41": "2027-01-12", "42": "2027-01-13", "43": "2027-01-14"}


def cases():
    plan = json.loads((ROOT / "prototype/carts.json").read_bytes())
    plan["jobs"].append(
        {
            "id": "43",
            "need": "2027-01-14",
            "qty": 1,
            "before": "RAIL-A",
            "after": "RAIL-A",
        }
    )
    for stock, wed, fri, mon in product(range(8, 17), (0, 2), (0, 2, 4), (0, 2, 4)):
        plan["stock"]["CLIP"]["on_hand"] = stock + 2
        supply = {
            f"2027-01-{day}": qty
            for day, qty in ((13, wed), (15, fri), (18, mon))
            if qty
        }
        plan["receipts"] = [
            {"id": "PO-" + day[-2:], "part": "CLIP", "qty": qty, "usable": day}
            for day, qty in supply.items()
        ]
        source = Snapshot({"schema": "change-impact.snapshot/1", "plan": plan})
        yield source, stock, Counter(supply)


def control(stock, supply, revised=True):
    # No path expansion or use of the allocator. All earlier claims outrank the current job.
    prior = 0
    for day, need in zip(
        NEED.values(),
        (10 if revised else 8, 4, 2),
        strict=True,
    ):
        by_day = stock + sum(qty for due, qty in supply.items() if due <= day)
        ready = max(0, min(need, by_day - prior))
        sourced = max(0, min(need, stock + sum(supply.values()) - prior))
        yield ready, sourced - ready, need - sourced
        prior += need


def result(rows):
    return [(r["on_time"], r["late"], r["unsourced"]) for r in rows]


def reversed_plan(src):
    doc = src.document
    for k in ("jobs", "receipts"):
        doc["plan"][k].reverse()
    return Snapshot(doc)


class MatchedWorkload(unittest.TestCase):
    def _check_followups(self, review, first, stock, moved, counts):
        """Compare the best next move with and without checking the original line."""
        direct = {
            (row["job"], use["receipt"], use["qty"])
            for row in review["after"]
            for use in row["allocations"]
            if use["kind"] == "scheduled" and use["late"]
        }
        remaining = {x["id"]: x["qty"] for x in review["receipts"]}
        remaining[first["line"]] -= first["qty"]
        initial = list(control(stock, moved))
        best_direct = best_all = 0
        seen = set()
        for action in review["actions"]:
            if action["kind"] != "move":
                continue
            job, line, qty = action["job"], action["line"], action["qty"]
            key = job, line, qty
            self.assertNotIn(key, seen)
            seen.add(key)
            counts["followups"] += 1
            candidate = moved.copy()
            original_day = "2027-01-" + line[-2:]
            need = NEED[job]
            self.assertEqual(action["usable"], original_day)
            self.assertEqual(
                action["proposal"],
                {
                    "type": "move",
                    "line": line,
                    "usable": need,
                    "qty": qty,
                },
            )
            # Dates can coincide after a split. A line may only spend its own balance.
            self.assertTrue(0 < qty <= remaining[line])
            candidate[original_day] -= qty
            candidate[need] += qty
            after = list(control(stock, candidate))
            recovered = [
                str(i + 41)
                for i, (old, new) in enumerate(zip(initial, after, strict=True))
                if old[1] + old[2] and not new[1] + new[2]
            ]
            self.assertEqual(action["effect"]["restored_jobs"], recovered)
            self.assertFalse(action["effect"]["losses"])
            self.assertEqual(
                action["also_for"],
                [
                    other
                    for other, old, new in zip(NEED, initial, after, strict=True)
                    if other != job and new[0] > old[0]
                ],
            )
            target = int(job) - 41
            self.assertEqual(action["gain"], after[target][0] - initial[target][0])
            best_all = max(best_all, len(recovered))
            if key in direct:
                best_direct = max(best_direct, len(recovered))
            else:
                counts["prior"] += 1
        self.assertLessEqual(direct, seen)
        if best_all > best_direct:
            counts["better"] += 1
            counts["extra_recoveries"] += best_all - best_direct

    def test_all_four_piece_timing_transitions_against_individual_units(self):
        from change_impact.analysis import compare_coverage

        days = ("", "2027-01-13", "2027-01-15", "2027-01-18", None)

        def allocation(units):
            amounts = Counter(units)
            return {
                "job": "A",
                "part": "P",
                "required": 4,
                "on_time": amounts[""],
                "late": sum(amounts[day] for day in days[1:-1]),
                "unsourced": amounts[None],
                "allocations": [
                    {"usable": day or None, "qty": qty, "late": bool(day)}
                    for day, qty in amounts.items()
                    if day is not None
                ],
            }

        states = list(combinations_with_replacement(days, 4))
        self.assertEqual(len(states), 70)
        for first, second in product(states, repeat=2):
            old, new = allocation(first), allocation(second)
            changed = compare_coverage([old], [new])["differences"]
            observed = changed[0] if changed else {}
            expected = Counter(
                (a, b) for a, b in zip(first, second, strict=True) if a and b and a < b
            )
            actual = Counter()
            for delay in observed.get("delayed_supply", []):
                actual[delay["from"], delay["to"]] += delay["qty"]
            self.assertEqual(expected, actual, (first, second))
            advanced = Counter(
                (a, b) for a, b in zip(first, second, strict=True) if a and b and a > b
            )
            earlier = Counter()
            for move in observed.get("earlier_supply", []):
                earlier[move["from"], move["to"]] += move["qty"]
            self.assertEqual(earlier, advanced, (first, second))
            reasons = observed.get("loss_reasons", [])
            self.assertEqual("later_supply" in reasons, bool(expected))
            self.assertEqual(
                "more_short" in reasons, first.count("") > second.count("")
            )
            self.assertEqual(
                "source_lost" in reasons, first.count(None) < second.count(None)
            )

    def test_regression(self):
        counts = Counter()
        for src, stock, supply in cases():
            r = analyze(src)
            swapped = reversed_plan(src)
            reverse = analyze(swapped)
            self.assertEqual(r["before"], reverse["before"])
            self.assertEqual(r["after"], reverse["after"])
            self.assertEqual(r["actions"], reverse["actions"])
            self.assertEqual(result(r["before"]), list(control(stock, supply, False)))
            oracle = list(control(stock, supply))
            self.assertEqual(result(r["after"]), oracle)
            counts["plans"] += 1
            known = {
                str(41 + i)
                for i, (_, late, missing) in enumerate(oracle)
                if late or missing
            }
            actual = {x["job"] for x in r["findings"] if x["short_after"]}
            self.assertEqual(known, actual)
            counts["short"] += len(known)
            for entry in r["findings"]:
                if entry["state"] in ("new", "worse"):
                    counts["worse_or_new"] += 1
                    counts["unchanged"] += int(entry["same_revision"])
            covered = not any(x[2] for x in oracle)
            if covered:
                self.assertFalse(
                    any(x["kind"] in {"investigate", "source"} for x in r["actions"])
                )
                counts["timing_only"] += int(bool(known))
            moves = [entry for entry in r["actions"] if entry["kind"] == "move"]
            self.assertEqual(len(moves), len(r["late_lines"]))
            prior_better = counts["better"]
            for i, line in enumerate(r["late_lines"]):
                (option,) = [
                    entry
                    for entry in moves
                    if entry["job"] == line["job"] and entry["line"] == line["receipt"]
                ]
                qty = line["qty"]
                self.assertEqual(
                    option["proposal"],
                    {
                        "type": "move",
                        "line": line["receipt"],
                        "usable": line["need"],
                        "qty": qty,
                    },
                )
                moved = supply.copy()
                moved[line["usable"]] -= qty
                moved[line["need"]] += qty
                self.assertGreaterEqual(min(moved.values()), 0)
                self.assertEqual(sum(moved.values()), sum(supply.values()))
                prediction = list(control(stock, moved))
                change = [option["proposal"]]
                review = preview(src, src.basis, change)
                after = review["after"]
                self.assertEqual(result(after), prediction)
                self._check_followups(review, change[0], stock, moved, counts)
                reversed_review = preview(swapped, swapped.basis, change)
                self.assertEqual(after, reversed_review["after"])
                self.assertEqual(review["actions"], reversed_review["actions"])
                j = int(line["job"]) - 41
                gain = prediction[j][0] - oracle[j][0]
                self.assertEqual(option["gain"], gain)
                counts["trials"] += 1
                counts["assigned"] += qty
                counts["gain"] += gain
                counts["full" if gain == qty else "partial" if gain else "none"] += 1
                if not i:
                    self.assertEqual(gain, qty)
                    counts["first"] += 1
                    if any(t[1] for t in prediction):
                        counts["residual"] += 1
                        counts["timing_residual"] += int(covered)
            counts["plans_improved"] += int(counts["better"] > prior_better)
        self.assertEqual(
            dict(counts),
            {
                "plans": 162,
                "short": 252,
                "worse_or_new": 171,
                "unchanged": 135,
                "timing_only": 70,
                "trials": 216,
                "followups": 418,
                "prior": 126,
                "better": 57,
                "plans_improved": 50,
                "extra_recoveries": 59,
                "full": 138,
                "partial": 15,
                "none": 63,
                "assigned": 376,
                "gain": 268,
                "first": 114,
                "residual": 68,
                "timing_residual": 38,
            },
        )
