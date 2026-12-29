import unittest
from pathlib import Path
from change_impact import analyze, load_snapshot, preview, Snapshot

ROOT = Path(__file__).resolve().parents[1]


class Paper(unittest.TestCase):
    def test_verified_pair_and_residual_impact_reach_paper(self):
        from change_impact.report import render

        src = load_snapshot(ROOT / "samples/three-jobs")
        original = render(analyze(src), "43")
        self.assertNotIn("No verified recovery", original)
        self.assertIn("Together", original)
        self.assertIn("L1", original)
        self.assertIn("L2", original)
        self.assertIn("restores coverage for jobs 42 and 43", original)
        move = {"type": "move", "line": "L2", "qty": 2, "usable": "2027-01-14"}
        later = render(preview(src, src.basis, [move]), "43")
        self.assertIn("restores coverage for jobs 42 and 43", later)
        self.assertIn("restores coverage for job 43", later)
        self.assertIn("42 remains short", later)
        self.assertNotIn("restored for none", later)
        successful = render(
            preview(
                src,
                src.basis,
                [
                    move,
                    {"type": "move", "line": "L1", "qty": 2, "usable": "2027-01-13"},
                ],
            ),
            "42",
        )
        self.assertNotIn("short on none", successful)
        self.assertIn("restored for jobs 42 and 43", successful)

    def test_press_sheet_explains_the_competing_job_and_build(self):
        from change_impact.report import render

        base = render(analyze(load_snapshot(ROOT / "examples/01-late-purchase")))
        self.assertIn("Job 41", base)
        self.assertIn("CART-B", base)
        self.assertIn("12 unheld", base)
        self.assertIn("No additional purchase", base)
        split = render(analyze(load_snapshot(ROOT / "samples/erp/serial-split.json")))
        self.assertIn("EC-7", split)
        self.assertIn("0099", split)
        self.assertIn("0100", split)
        self.assertIn("1 × CART-B · 1 × CART-A", split)

    def test_scenario_sheet_keeps_action_price_and_receipt(self):
        from change_impact.report import render

        src = load_snapshot(ROOT / "samples/erp/work-center.json")
        result = preview(
            src,
            src.basis,
            [
                {
                    "type": "move",
                    "line": "PO-72/1",
                    "qty": 2,
                    "usable": "2027-01-13",
                    "premium_minor": 1000,
                },
                {"type": "route", "route": "Cover-1"},
            ],
        )
        sheet = render(result, "42")
        for value in ("Cover-1", "PO-72/1", "USD 35.00", "USD 85.00"):
            self.assertIn(value, sheet)

    def test_trace_action_and_undo_on_the_same_sheet(self):
        from change_impact.report import render

        src = load_snapshot(ROOT / "examples/01-late-purchase")
        result = analyze(src)
        html = render(result)
        for value in [
            "Job 42",
            "PO-72/1",
            "jobs.csv",
            "assemblies.csv",
            "receipts.csv",
            "stock.csv",
            "right",
            "fastener",
            "2027-01-13",
            src.basis,
            "whole-pieces/2",
            "2 of 4",
            "2027-01-15",
            "4 of 4",
            "Snapshot",
        ]:
            self.assertIn(value, html)
        self.assertNotIn("<script", html)
        self.assertNotIn("<form", html)
        modified = preview(src, src.basis, [result["actions"][0]["proposal"]])
        self.assertIn("Scenario", render(modified))
        self.assertIn("restored", render(modified).lower())
        with self.assertRaises(ValueError):
            render(modified, "absent")

    def test_cancellation_no_new_purchase_language_or_lost_path(self):
        from change_impact.report import render

        result = analyze(load_snapshot(ROOT / "examples/03-paths-cancel"))
        page = render(result)
        self.assertIn("left", page)
        self.assertIn("right", page)
        self.assertIn("No material shortage", page)
        self.assertNotIn("Expedite", page)

    def test_identifiers_are_text_and_no_raw_html_executes(self):
        from change_impact.report import render

        src = load_snapshot(ROOT / "examples/01-late-purchase").document
        src["plan"]["receipts"][0]["id"] = "<script>bad()</script>"
        del src["records"]
        page = render(analyze(Snapshot(src)))
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
