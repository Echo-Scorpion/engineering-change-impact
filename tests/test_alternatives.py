"""A confirmed shortage is not permission to add unbounded supply."""

import unittest
from pathlib import Path

from change_impact import Snapshot, analyze, load_snapshot, preview

ROOT = Path(__file__).resolve().parents[1]
SUB = {
    "id": "ALT-7",
    "job": "42",
    "revision": "CART-A",
    "slots": ["left", "fastener"],
    "part": "CLIP",
    "alternative": "PIN",
    "replace": 1,
    "with": 2,
    "plant": "West",
    "approved": True,
    "start": "2027-01-01",
    "until": "2027-02-01",
}
OFFER = {
    "id": "Q-13",
    "supplier": "North",
    "part": "CLIP",
    "unit": "sleeve",
    "minimum": 1,
    "multiple": 2,
    "price_minor": 150,
    "max_packs": 4,
    "approved": True,
    "plant": "West",
    "start": "2027-01-01",
    "arrival": "2027-01-12T09:30",
    "lead_days": 1,
    "reliability_bp": 9700,
}
CAL = {
    "id": "Weekdays",
    "weekdays": [1, 2, 3, 4, 5],
    "start": "08:00",
    "cutoff": "15:00",
    "end": "16:00",
    "inspection_minutes": 30,
    "closed": [],
    "inspection_closed": [],
}


def source(case="04-partial-order", **custom):
    raw = load_snapshot(ROOT / "examples" / case).document
    plan = raw["plan"]
    plan["stock"]["PIN"] = {"on_hand": 4, "held": 0}
    context = {
        "plant": "West",
        "as_of": "2027-01-11",
        "substitutes": [SUB],
        "offers": [OFFER],
        "currency": "USD",
        "calendar": CAL,
        "conversions": [{"part": "CLIP", "unit": "sleeve", "pieces": 3}],
        **custom,
    }
    return Snapshot({"schema": raw["schema"], "plan": plan, "context": context})


class Alternatives(unittest.TestCase):
    def test_revision_driver_does_not_include_a_hypothetical_substitution(self):
        sub = {**SUB, "job": "41", "revision": "CART-B", "slots": ["right", "fastener"]}
        src = source(substitutes=[sub])
        result = preview(
            src, src.basis, [{"type": "substitute", "approval": "ALT-7", "qty": 1}]
        )
        (risk,) = result["findings"]
        self.assertEqual(risk["job"], "42")
        self.assertEqual(risk["drivers"], [{"job": "41", "delta": 2, "changes": [0]}])
        self.assertEqual(risk["short_after"], 1)

    def test_followup_quote_uses_the_next_free_inspection_slot(self):
        doc = load_snapshot(ROOT / "samples/bearings.json").document
        doc["plan"]["stock"]["B-18"]["on_hand"] = 0
        doc["context"]["calendar"]["inspection_minutes"] = 75
        for bid in doc["context"]["offers"]:
            bid["arrival"] = "2027-01-13T14:30"
        src = Snapshot(doc)
        first = {"type": "source", "offer": "Q-24", "qty": 1}
        result = preview(src, src.basis, [first])
        (candidate,) = [a for a in result["actions"] if a["kind"] == "source"]
        both = preview(src, src.basis, [first, candidate["proposal"]])
        actual = both["evidence"]["sourcing"][-1]["first_usable"]
        self.assertEqual(actual, "2027-01-14T09:00")
        self.assertEqual(candidate["usable"], actual[:10])
        offers = {x["id"]: x["first_usable"] for x in result["evidence"]["offers"]}
        self.assertEqual(offers, {"Q-24": "2027-01-13T15:45", "Q-25": actual})

    def test_supply_for_an_unsourced_piece_does_not_delay_the_first_one(self):
        doc = load_snapshot(ROOT / "samples/pump.json").document
        doc["context"]["offers"][1]["arrival"] = "2027-01-18T10:00"
        src = Snapshot(doc)
        action = {"type": "source", "offer": "Q-25", "qty": 1}
        result = preview(src, src.basis, [action])
        self.assertEqual(
            [u["usable"] for u in result["after"][-1]["allocations"]],
            ["2027-01-15", "2027-01-18"],
        )
        self.assertEqual(result["effect"]["losses"], [])
        self.assertEqual(result["effect"]["remaining_jobs"], ["72"])

    def test_resequencing_can_delay_only_the_first_of_two_pieces(self):
        src = Snapshot(
            {
                "schema": "change-impact.snapshot/1",
                "plan": {
                    "stock": {"P": {"on_hand": 0, "held": 0}},
                    "assemblies": {"R": {"piece": ["P", 1]}},
                    "jobs": [
                        {
                            "id": k,
                            "need": f"2027-01-{day}",
                            "qty": qty,
                            "before": "R",
                            "after": "R",
                        }
                        for k, day, qty in (("A", 12, 2), ("B", 13, 1))
                    ],
                    "receipts": [
                        {"id": k, "part": "P", "qty": qty, "usable": f"2027-01-{day}"}
                        for k, day, qty in (("L1", 13, 1), ("L2", 15, 2))
                    ],
                },
            }
        )
        effect = preview(src, src.basis, [{"type": "sequence", "order": ["B", "A"]}])[
            "effect"
        ]
        self.assertEqual(effect["restored_jobs"], ["B"])
        (loss,) = effect["losses"]
        self.assertEqual(loss["job"], "A")
        self.assertEqual(loss["loss_reasons"], ["later_supply"])
        self.assertEqual(loss["last_usable_before"], loss["last_usable_after"])
        self.assertEqual(
            loss["delayed_supply"],
            [{"qty": 1, "from": "2027-01-13", "to": "2027-01-15"}],
        )
        from change_impact.report import render

        switched = preview(src, src.basis, [{"type": "sequence", "order": ["B", "A"]}])
        self.assertIn("1 delayed from 2027-01-13 to 2027-01-15", render(switched, "B"))

    def test_rank_replayed_options_without_merging_different_parts(self):
        result = analyze(source())
        moves = {a["kind"]: a for a in result["actions"]}
        self.assertIn("substitute", moves)
        self.assertIn("source", moves)
        self.assertEqual(moves["source"]["qty"], 1)
        self.assertEqual(moves["source"]["pieces"], 6)
        self.assertEqual(moves["source"]["effect"]["cost_minor"], 300)
        self.assertEqual(moves["substitute"]["effect"]["restored_jobs"], ["42"])
        self.assertEqual(moves["substitute"]["outcome"], "effective")
        self.assertEqual(moves["move"]["outcome"], "partial")
        self.assertEqual(moves["investigate"]["qty"], 1)
        self.assertEqual(result["actions"][0]["kind"], "substitute")

    def test_short_substitute_cannot_be_presented_as_restored_demand(self):
        doc = source().document
        doc["plan"]["stock"]["PIN"]["held"] = 4
        (option,) = [
            a for a in analyze(Snapshot(doc))["actions"] if a["kind"] == "substitute"
        ]
        self.assertEqual(option["outcome"], "displaces")
        self.assertEqual(option["effect"]["restored_jobs"], [])
        self.assertEqual(option["effect"]["losses"][0]["part"], "PIN")

    def test_approved_substitution_is_scoped_to_one_occurrence(self):
        src = source()
        action = {"type": "substitute", "approval": "ALT-7", "qty": 2}
        result = preview(src, src.basis, [action])
        self.assertEqual(
            [(v["part"], v["required"]) for v in result["after"] if v["job"] == "42"],
            [("CLIP", 2), ("PIN", 4)],
        )
        self.assertEqual(result["effect"]["restored_jobs"], ["42"])
        self.assertEqual(result["evidence"]["substitutions"][0]["replacement_qty"], 4)
        self.assertFalse(result["actions"])
        with self.assertRaises(ValueError):
            preview(src, src.basis, [{**action, "qty": 3}])
        with self.assertRaises(ValueError):
            preview(src, src.basis, [action, action])

    def test_ineligible_options_cannot_be_forced(self):
        for override in (
            {"approved": False},
            {"until": "2027-01-13"},
            {"plant": "East"},
            {"revision": "CART-B"},
            {"slots": ["bad"]},
        ):
            src = source(substitutes=[{**SUB, **override}])
            with self.subTest(override=override), self.assertRaises(ValueError):
                preview(
                    src,
                    src.basis,
                    [{"type": "substitute", "approval": "ALT-7", "qty": 1}],
                )

    def test_only_unsourced_demand_enters_pack_rounding(self):
        src = source()
        proposal = {"type": "source", "offer": "Q-13", "qty": 1}
        result = preview(src, src.basis, [proposal])
        (bid,) = result["evidence"]["sourcing"]
        self.assertEqual(
            (bid["packs"], bid["pieces"], bid["excess"], bid["cost_minor"]),
            (2, 6, 5, 300),
        )
        self.assertEqual(result["effect"]["cost_minor"], 300)
        self.assertEqual(bid["first_usable"], "2027-01-12T10:00")
        self.assertEqual(result["effect"]["restored_jobs"], ["42"])
        for illegal in ([proposal, proposal], [{**proposal, "qty": 2}]):
            with self.assertRaises(ValueError):
                preview(src, src.basis, illegal)

    def test_no_duplicate_buy_when_late_only(self):
        src = source("01-late-purchase")
        self.assertNotIn("source", [a["kind"] for a in analyze(src)["actions"]])
        with self.assertRaises(ValueError):
            preview(src, src.basis, [{"type": "source", "offer": "Q-13", "qty": 1}])

    def test_missing_or_over_capacity_offer(self):
        for values in (
            {"conversions": []},
            {"offers": [{**OFFER, "max_packs": 1}]},
            {"offers": [{**OFFER, "approved": False}]},
            {"offers": [{**OFFER, "lead_days": 5}]},
        ):
            with self.subTest(**values), self.assertRaises(ValueError):
                src = source(**values)
                preview(src, src.basis, [{"type": "source", "offer": "Q-13", "qty": 1}])

    def test_reprioritizing_exposes_harm(self):
        src = source("01-late-purchase")
        moved = preview(src, src.basis, [{"type": "sequence", "order": ["42", "41"]}])
        self.assertEqual(moved["effect"]["restored_jobs"], ["42"])
        self.assertEqual(moved["effect"]["newly_short_jobs"], ["41"])
        self.assertEqual(moved["effect"]["losses"][0]["job"], "41")
