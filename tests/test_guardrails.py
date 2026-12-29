"""Regression cases from reviewing the interactive, CSV and ERP boundaries."""

import unittest
from pathlib import Path

from change_impact import Snapshot, analyze, load_snapshot, preview
from change_impact.analysis import compare_coverage

ROOT = Path(__file__).resolve().parents[1]


class Guardrails(unittest.TestCase):
    def test_known_closure_blocks_an_assumed_same_day_move(self):
        src = load_snapshot(ROOT / "samples/erp/inspection.json")
        decision = analyze(src)
        (candidate,) = [x for x in decision["actions"] if x["kind"] == "move"]
        self.assertEqual(candidate["outcome"], "blocked")
        self.assertIn("inspection", candidate["reason"])
        with self.assertRaisesRegex(ValueError, "inspection"):
            preview(
                src,
                src.basis,
                [{"type": "move", "qty": 1, "line": "PO-72/1", "usable": "2027-01-13"}],
            )

    def test_arrivals_cannot_simultaneously_use_one_inspector(self):
        base = load_snapshot(ROOT / "samples/erp/inspection.json").document
        ctx = base["context"]
        ctx["calendar"].update(inspection_closed=[], inspection_minutes=80)
        order = ctx["orders"][0]
        order["arrivals"].append({"id": "R2", "arrived": "2027-01-13T14:00", "qty": 1})
        base["plan"]["receipts"] = []
        base["plan"]["stock"]["CLIP"] = {"on_hand": 16, "held": 4}
        r = analyze(Snapshot(base))
        receipts = r["evidence"]["orders"][0]["arrivals"]
        self.assertEqual(
            [x["forecast"] for x in receipts], ["2027-01-13T15:20", "2027-01-14T08:40"]
        )
        self.assertEqual(r["after"][-1]["late"], 1)
        self.assertEqual(
            [x["qty"] for x in r["actions"] if x["kind"] == "inspect"], [1, 1]
        )
        order["arrivals"].reverse()
        self.assertEqual(analyze(Snapshot(base))["after"], r["after"])

    def test_cutoff_and_observation_minute_limit_options(self):
        doc = load_snapshot(ROOT / "samples/erp/earlier.json").document
        doc["context"].update(as_of="2027-01-13", captured_at="2027-01-13T15:00")
        src = Snapshot(doc)
        self.assertEqual(analyze(src)["actions"][0]["outcome"], "blocked")
        with self.assertRaisesRegex(ValueError, "past"):
            preview(
                src,
                src.basis,
                [
                    {
                        "type": "move",
                        "line": "PO-72/1",
                        "arrival": "2027-01-13T14:00",
                        "qty": 2,
                    }
                ],
            )
        src = Snapshot(
            {**doc, "context": {**doc["context"], "captured_at": "2027-01-13T14:59"}}
        )
        self.assertEqual(analyze(src)["actions"][0]["outcome"], "effective")
        with self.assertRaises(ValueError):
            doc["context"]["captured_at"] = "2027-01-14T09:00"
            analyze(Snapshot(doc))

    def test_no_claim_that_a_later_assigned_day_is_harmless(self):
        def row(day):
            return {
                "job": "1",
                "part": "P",
                "required": 2,
                "on_time": 0,
                "late": 2,
                "unsourced": 0,
                "allocations": [{"qty": 2, "usable": day}],
                "confirmed_on_time": 0,
            }

        effect = compare_coverage([row("2027-01-15")], [row("2027-01-18")])
        self.assertEqual(len(effect["losses"]), 1)
        self.assertEqual(effect["losses"][0]["last_usable_after"], "2027-01-18")

    def test_source_downgrade_remains_visible_inside_same_day_coverage(self):
        doc = load_snapshot(ROOT / "examples/02-same-day").document
        doc["plan"]["jobs"][0]["need"] = doc["plan"]["jobs"][1]["need"]
        src = Snapshot(doc)
        swap = preview(src, src.basis, [{"type": "sequence", "order": ["42", "41"]}])
        self.assertEqual(swap["effect"]["losses"][0]["job"], "41")
        self.assertGreater(
            swap["effect"]["losses"][0]["confirmed_before"],
            swap["effect"]["losses"][0]["confirmed_after"],
        )

    def test_zero_demand_conversion_or_unreviewed_alias_stops(self):
        doc = load_snapshot(ROOT / "samples/erp/earlier.json").document
        doc["context"]["configuration"] = "Cold"
        doc["context"]["effectivity"][0].update(configuration="Hot")
        result = analyze(Snapshot(doc))
        self.assertFalse(result["actions"])
        self.assertEqual(result["evidence"]["effectivity"][0]["keep"], 2)
        del doc["context"]["configuration"]
        with self.assertRaisesRegex(ValueError, "configuration"):
            analyze(Snapshot(doc))

    def test_offer_excess_cannot_become_authority_for_a_second_quote(self):
        src = load_snapshot(ROOT / "samples/pump.json")
        decision = analyze(src)
        quote = next(
            x
            for x in decision["actions"]
            if x["kind"] == "source" and x["supplier"] == "Delta Supply"
        )
        new = preview(src, src.basis, [quote["proposal"]])
        self.assertEqual(new["exposure"][0]["after"]["unused_incoming"], 1)
        self.assertEqual(new["evidence"]["sourcing"][0]["excess"], 1)
        self.assertFalse(any(x["kind"] == "source" for x in new["actions"]))
