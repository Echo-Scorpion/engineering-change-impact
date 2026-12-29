"""Dated decisions must be intelligible even when the item labels did not change."""

import unittest
from pathlib import Path

from change_impact import Snapshot, analyze, load_snapshot, preview

ROOT = Path(__file__).resolve().parents[1]
ERP = ROOT / "samples/erp"


def sample(name):
    return load_snapshot(ERP / (name + ".json"))


class History(unittest.TestCase):
    def test_later_clearance_cannot_be_earlier_history_on_the_same_date(self):
        from change_impact import compare

        cleared = sample("cleared").document
        held = sample("inspection").document
        held["context"]["captured_at"] = "2027-01-13T14:15"
        cleared["context"]["captured_at"] = "2027-01-13T14:45"
        forward = compare(Snapshot(held), Snapshot(cleared))
        self.assertEqual(forward["coverage"]["differences"][-1]["gain"], 1)
        for later in (Snapshot(cleared), sample("cleared")):
            with self.assertRaisesRegex(ValueError, "earlier"):
                compare(later, Snapshot(held))

    def test_dated_effectivity_diff_identifies_the_kept_cart(self):
        from change_impact import compare

        old, new = sample("earlier"), sample("serial-split")
        result = compare(old, new)
        self.assertEqual(result["current_basis"], new.basis)
        self.assertEqual(result["previous_basis"], old.basis)
        self.assertTrue(result["superseded"])
        self.assertEqual(result["changed"], ["context.as_of", "context.effectivity"])
        (release,) = result["releases"]
        self.assertEqual(release["current"]["kept_serials"], ["0099"])
        self.assertEqual(release["current"]["adopt"], 1)
        self.assertEqual(result["coverage"]["remaining_jobs"], ["42"])
        self.assertEqual(result["coverage"]["differences"][-1]["gain"], 1)
        self.assertNotIn("actions", result)
        self.assertFalse(compare(old, old)["superseded"])
        with self.assertRaisesRegex(ValueError, "earlier"):
            compare(new, old)

    def test_one_piece_does_not_become_two(self):
        from change_impact import compare

        held, cleared = sample("inspection"), sample("cleared")
        delta = compare(held, cleared)
        self.assertIn("context.calendar", delta["changed"])
        self.assertIn("context.orders", delta["changed"])
        self.assertEqual(delta["coverage"]["differences"][-1]["gain"], 1)
        for name, job, qty in (
            ("earlier", "42", 2),
            ("serial-split", "42", 1),
            ("protected", "41", 2),
            ("inspection", "42", 2),
            ("cleared", "42", 1),
        ):
            result = analyze(sample(name))
            (risk,) = result["findings"]
            self.assertEqual(
                (risk["job"], risk["short_after"], risk["unsourced"]), (job, qty, 0)
            )
            self.assertNotIn("source", [a["kind"] for a in result["actions"]])

    def test_retained_and_adopted_occurrences_are_both_explainable(self):
        result = analyze(sample("serial-split"))
        occurrences = result["requirements"]["after"]
        self.assertEqual(
            [v["qty"] for v in occurrences if v["job"] == "41"], [2, 2, 2, 3]
        )
        self.assertEqual(occurrences[3]["revision"], "CART-B")
        self.assertEqual(occurrences[3]["path"][-1]["parent"], "RAIL-B")
        self.assertEqual(occurrences[3]["path"][-1]["factor"], 3)
        self.assertEqual(occurrences[5]["job"], "42")
        row = analyze(load_snapshot(ROOT / "examples/01-late-purchase"))[
            "requirements"
        ]["after"][1]
        self.assertEqual([step["record"] for step in row["path"]], [5, 9])

    def test_lot_split_can_never_silently_reassign_a_unit(self):
        doc = sample("earlier").document
        rule = doc["context"]["effectivity"][0]
        for key in ("serials", "serial_from", "serial_through"):
            del rule[key]
        rule.update(lot_units={"X": 1, "Y": 1}, lots=["Y"])
        current = analyze(Snapshot(doc))
        self.assertEqual(current["evidence"]["effectivity"][0]["kept_lots"], {"X": 1})
        self.assertEqual(current["after"][1]["late"], 1)
        for invalid in (
            {"lot_units": {"X": 2, "Y": 1}},
            {"lots": ["Y", "Y"]},
            {"lot_units": {"X": 1}},
            {"serials": ["0001", "0002"]},
        ):
            bad = Snapshot(doc).document
            bad["context"]["effectivity"][0].update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                analyze(Snapshot(bad))

    def test_three_bearing_orders_and_recoverable_spares(self):
        src = load_snapshot(ROOT / "samples/bearings.json")
        original = analyze(src)
        keep, alternate, must = original["evidence"]["effectivity"]
        self.assertEqual([r["adopt"] for r in (keep, alternate, must)], [0, 1, 2])
        self.assertEqual(keep["kept_serials"], ["0098"])
        (affected,) = original["findings"]
        self.assertEqual(
            (affected["job"], affected["late"], affected["unsourced"]), ("A03", 1, 1)
        )
        move = {
            "type": "move",
            "line": "L-18",
            "qty": 1,
            "usable": "2027-01-13",
            "premium_minor": 500,
        }
        use = {"type": "substitute", "approval": "ALT-8", "qty": 1}
        result = preview(src, src.basis, [use, move])
        self.assertFalse(result["effect"]["remaining_jobs"])
        self.assertEqual(result["effect"]["cost_minor"], 700)
        item = result["exposure"][0]
        self.assertEqual(item["part"], "B-16")
        self.assertEqual(
            [item[k]["idle_stock"] for k in ["before", "proposed", "after"]], [0, 3, 2]
        )
        self.assertEqual(result["requirements"]["after"][1]["part"], "B-16")
        self.assertEqual(result["requirements"]["after"][1]["approval"], "ALT-8")
        self.assertEqual(result["requirements"]["after"][2]["part"], "B-18")
        self.assertTrue(
            all(x["status"] == "conditional" for x in result["evidence"]["production"])
        )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            preview(
                src,
                src.basis,
                [use, move, {"type": "source", "offer": "Q-24", "qty": 1}],
            )

    def test_arrival_and_forecast_are_distinct_from_undated_stock(self):
        current = analyze(sample("inspection"))
        (stock,) = current["exposure"]
        self.assertEqual(stock["after"]["idle_stock"], 0)
        self.assertEqual(stock["after"]["unused_incoming"], 0)
        self.assertEqual(current["after"][-1]["confirmation_gap"], 2)
        doc = sample("earlier").document
        doc["plan"]["receipts"][0]["usable"] = "2027-01-09"
        with self.assertRaisesRegex(ValueError, "past"):
            analyze(Snapshot(doc))
