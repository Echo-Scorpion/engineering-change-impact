import unittest
from pathlib import Path
from change_impact import Snapshot, analyze, load_snapshot, preview

ROOT = Path(__file__).resolve().parents[1]
CAL = {
    "id": "CAL-3",
    "weekdays": [1, 2, 3, 4, 5],
    "start": "08:00",
    "cutoff": "15:00",
    "end": "16:00",
    "inspection_minutes": 30,
    "closed": [],
    "inspection_closed": [],
}


def received(
    *, clear=None, calendar=CAL, arrival="2027-01-13T15:00", as_of="2027-01-13"
):
    plan = load_snapshot(ROOT / "examples/01-late-purchase").document["plan"]
    plan["stock"]["CLIP"] = {"on_hand": 15, "held": 2 if clear else 3}
    plan["receipts"][0]["qty"] = 1
    part = {"id": "R1", "qty": 1, "arrived": arrival}
    if clear:
        part["cleared"] = clear
    context = {
        "plant": "West",
        "as_of": as_of,
        "stock_includes_arrivals": True,
        "orders": [{"id": "PO-72/1", "part": "CLIP", "qty": 2, "arrivals": [part]}],
    }
    if calendar:
        context["calendar"] = calendar
    return Snapshot(
        {"schema": "change-impact.snapshot/1", "plan": plan, "context": context}
    )


class Receiving(unittest.TestCase):
    def test_open_line_cannot_claim_same_day_after_receiving_cutoff(self):
        doc = load_snapshot(ROOT / "samples/erp/cleared.json").document
        doc["context"]["captured_at"] = "2027-01-13T15:01"
        doc["plan"]["receipts"][0]["usable"] = "2027-01-13"
        with self.assertRaisesRegex(ValueError, "PO-72/1.*2027-01-14"):
            analyze(Snapshot(doc))
        doc["plan"]["receipts"][0]["usable"] = "2027-01-14"
        result = analyze(Snapshot(doc))
        self.assertEqual(result["after"][-1]["late"], 1)

    def test_open_lines_share_the_remaining_inspection_minutes(self):
        doc = load_snapshot(ROOT / "samples/erp/earlier.json").document
        ctx = doc["context"]
        ctx.update(as_of="2027-01-13", captured_at="2027-01-13T14:30")
        ctx["calendar"]["inspection_minutes"] = 60
        doc["plan"]["receipts"] = [
            {"id": code, "part": "CLIP", "qty": 1, "usable": "2027-01-13"}
            for code in ("A", "B")
        ]
        with self.assertRaisesRegex(ValueError, "inspection"):
            analyze(Snapshot(doc))
        doc["plan"]["receipts"][1]["usable"] = "2027-01-14"
        src = Snapshot(doc)
        result = analyze(src)
        self.assertEqual(result["after"][-1]["late"], 1)
        self.assertEqual(result["actions"][0]["outcome"], "blocked")
        with self.assertRaisesRegex(ValueError, "inspection"):
            preview(
                src,
                src.basis,
                [{"type": "move", "line": "B", "qty": 1, "usable": "2027-01-13"}],
            )

    def test_cleared_partial_counted_once(self):
        r = analyze(received(clear="2027-01-13T14:30", arrival="2027-01-13T14:00"))
        v = r["after"][-1]
        self.assertEqual((v["on_time"], v["late"], v["unsourced"]), (3, 1, 0))
        self.assertEqual(v["confirmed_on_time"], 3)
        self.assertEqual(r["evidence"]["orders"][0]["open"], 1)
        self.assertEqual([(x["kind"], x["qty"]) for x in r["actions"]], [("move", 1)])

    def test_cutoff_is_exclusive_and_pending_is_not_a_purchase(self):
        r = analyze(received())
        v = r["after"][-1]
        self.assertEqual((v["on_time"], v["late"], v["unsourced"]), (2, 2, 0))
        self.assertEqual(v["confirmed_on_time"], 2)
        self.assertEqual(
            r["evidence"]["orders"][0]["arrivals"][0]["forecast"], "2027-01-14T08:30"
        )
        self.assertEqual(
            [(x["receipt"], x["qty"]) for x in r["late_lines"]], [("PO-72/1", 1)]
        )
        self.assertCountEqual([x["kind"] for x in r["actions"]], ["inspect", "move"])

    def test_calendar_change_and_confirmed_are_distinct(self):
        early = received(arrival="2027-01-13T14:59")
        r = analyze(early)
        self.assertEqual(r["after"][-1]["on_time"], 3)
        self.assertEqual(r["after"][-1]["confirmed_on_time"], 2)
        self.assertEqual(r["after"][-1]["forecast_on_time"], 1)
        late = received(
            arrival="2027-01-13T14:59",
            calendar={**CAL, "inspection_closed": ["2027-01-13"]},
        )
        self.assertNotEqual(early.basis, late.basis)
        self.assertEqual(analyze(late)["after"][-1]["late"], 2)
        with self.assertRaises(ValueError):
            preview(late, early.basis, [])

    def test_missing_or_conflicting_evidence_cannot_make_advice(self):
        for src in (
            received(calendar=None),
            received(clear="2027-01-12T12:00"),
            received(clear="2027-01-14T12:00"),
        ):
            with self.assertRaises(ValueError):
                analyze(src)
        for wrong in ["remaining", "split", "held", "basis"]:
            doc = received().document
            if wrong == "remaining":
                doc["plan"]["receipts"][0]["qty"] = 2
            if wrong == "split":
                order = doc["context"]["orders"][0]
                order["arrivals"] *= 2
            if wrong == "held":
                doc["plan"]["stock"]["CLIP"]["held"] = 0
            if wrong == "basis":
                del doc["context"]["stock_includes_arrivals"]
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                analyze(Snapshot(doc))
