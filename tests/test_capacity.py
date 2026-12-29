import unittest
from pathlib import Path

from change_impact import Snapshot, analyze, load_snapshot, preview

ROOT = Path(__file__).resolve().parents[1]
SHIFT = {
    "id": "North",
    "weekdays": [1, 2, 3, 4, 5],
    "start": "08:00",
    "cutoff": "15:00",
    "end": "16:00",
    "inspection_minutes": 30,
    "closed": [],
    "inspection_closed": [],
}
EARLY = {
    "type": "move",
    "line": "PO-72/1",
    "qty": 2,
    "usable": "2027-01-13",
    "premium_minor": 600,
}


def scenario(minutes=40, **kwargs):
    doc = load_snapshot(ROOT / "examples/01-late-purchase").document
    doc["context"] = {
        "plant": "West",
        "as_of": "2027-01-11",
        "calendar": SHIFT,
        "currency": "USD",
        "resources": [
            {"id": "Bench", "days": {"2027-01-13": minutes, "2027-01-15": 120}}
        ],
        "operations": [
            {
                "job": "42",
                "resource": "Bench",
                "minutes": 40,
                "due": "2027-01-13",
                "delay_cost_minor": 1200,
            }
        ],
        **kwargs,
    }
    return Snapshot(doc)


class Capacity(unittest.TestCase):
    def test_kit_confirmation_is_specific_to_the_checked_configuration(self):
        doc = scenario().document
        doc["plan"]["stock"]["CLIP"]["on_hand"] += 2
        ctx = doc["context"]
        ctx["configuration"] = "Standard"
        proof = {"checked": True, "day": "2027-01-11", "revision": "CART-A"}
        ctx["operations"][0]["handoff"] = proof

        def kit():
            return analyze(Snapshot(doc))["evidence"]["production"][0]["kit"]

        self.assertEqual(kit(), "recheck")
        proof["configuration"] = "Standard"
        self.assertEqual(kit(), "checked")
        ctx["configuration"] = "Extended"
        self.assertEqual(kit(), "recheck")
        del ctx["configuration"]
        self.assertEqual(kit(), "recheck")

    def test_premium_has_no_schedule_benefit_when_machine_unavailable(self):
        src = scenario(minutes=0)
        r = preview(src, src.basis, [EARLY])
        self.assertEqual(r["effect"]["restored_jobs"], ["42"])
        self.assertEqual(r["effect"]["production_restored"], [])
        self.assertEqual(r["effect"]["break_even_minor"], 0)
        self.assertEqual(r["evidence"]["production"][0]["first_slot"], "2027-01-15")
        self.assertEqual(r["evidence"]["production"][0]["status"], "late")
        self.assertEqual(analyze(src)["actions"][0]["outcome"], "capacity")

    def test_capacity_is_a_bound_and_checked_handoff_is_distinct(self):
        src = scenario()
        r = preview(src, src.basis, [EARLY])
        self.assertEqual(r["effect"]["production_restored"], ["42"])
        self.assertEqual(r["effect"]["break_even_minor"], 1200)
        self.assertEqual(r["effect"]["net_avoided_minor"], 600)
        self.assertEqual(r["evidence"]["production"][0]["kit"], "unconfirmed")
        self.assertEqual(r["evidence"]["production"][0]["status"], "conditional")
        with self.assertRaises(ValueError):
            preview(src, src.basis, [{**EARLY, "premium_minor": -50}])

    def test_late_arrival_at_cutoff_cannot_help_wednesday(self):
        src = scenario()
        action = {
            "type": "move",
            "line": "PO-72/1",
            "arrival": "2027-01-13T15:00",
            "qty": 2,
        }
        r = preview(src, src.basis, [action])
        self.assertEqual(r["effect"]["restored_jobs"], [])
        self.assertEqual(r["late_lines"][0]["usable"], "2027-01-14")
        self.assertEqual(r["effect"]["cost_minor"], None)

    def test_finite_capacity_cannot_be_used_twice(self):
        ops = [
            {"job": job, "resource": "Bench", "minutes": 40, "due": "2027-01-13"}
            for job in ("42", "41")
        ]
        src = scenario(operations=ops)
        rows = preview(src, src.basis, [EARLY])["evidence"]["production"]
        self.assertEqual(
            [(x["job"], x["first_slot"]) for x in rows],
            [("41", "2027-01-13"), ("42", "2027-01-15")],
        )
        src = scenario(
            operations=ops, resources=[{"id": "Bench", "days": {"2027-01-13": 40}}]
        )
        self.assertEqual(
            preview(src, src.basis, [EARLY])["evidence"]["production"][1]["status"],
            "beyond_horizon",
        )

    def test_scenario_cannot_claim_knowing_confirmation_earned_for_old_material(self):
        op = {
            "job": "42",
            "resource": "Bench",
            "minutes": 40,
            "due": "2027-01-13",
            "handoff": {"checked": True, "day": "2027-01-13", "revision": "CART-B"},
        }
        src = scenario(operations=[op])
        with self.assertRaisesRegex(ValueError, "handoff"):
            analyze(src)
