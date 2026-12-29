import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "samples/three-jobs"
FIRST = ROOT / "examples/01-late-purchase"
MOVE = {"type": "move", "line": "L2", "qty": 2, "usable": "2027-01-14"}
BOTH = [MOVE, {"type": "move", "line": "L1", "qty": 2, "usable": "2027-01-13"}]


class Replay(unittest.TestCase):
    def test_one_piece_can_improve_two_jobs_but_only_restore_one(self):
        from change_impact import load_snapshot, preview
        from change_impact.report import render

        src = load_snapshot(CASE)
        started = [MOVE, {**MOVE, "line": "L1", "qty": 1}]
        review = preview(src, src.basis, started)
        moves = [a for a in review["actions"] if a["kind"] == "move"]
        self.assertEqual([m["need"] for m in moves], ["2027-01-13", "2027-01-14"])
        self.assertEqual(moves[0]["also_for"], ["43"])
        for item, left in zip(moves, (1, 2), strict=True):
            self.assertEqual(item["qty"], 1)
            end = preview(src, src.basis, [*started, item["proposal"]])
            self.assertEqual(end["after"][1]["late"], left)
            self.assertEqual(end["effect"]["restored_jobs"], ["43"])
            self.assertNotIn(
                "No material shortage under the dates shown", render(end, "43")
            )
            self.assertIn("Material still short for job 42.", render(end, "43"))
        page = render(review, "43")
        self.assertIn("Compare these dates separately", page)
        self.assertIn("L1 can be ready by 2027-01-13", page)
        self.assertIn("L1 can be ready by 2027-01-14", page)
        self.assertIn("Job 42 remains short by 1 CLIP", page)
        self.assertIn("Job 42 remains short by 2 CLIP", page)

    def test_original_line_can_restore_both_jobs_after_the_late_allocation_swaps(self):
        from change_impact import load_snapshot, preview

        src = load_snapshot(CASE)
        first = preview(src, src.basis, [MOVE])
        options = [a for a in first["actions"] if a["kind"] == "move"]
        self.assertEqual(
            [a["proposal"] for a in options],
            [BOTH[1], {**BOTH[1], "usable": "2027-01-14"}],
        )
        self.assertEqual(options[0]["effect"]["restored_jobs"], ["42", "43"])
        self.assertEqual(options[1]["effect"]["remaining_jobs"], ["42"])
        for item in options:
            final = preview(src, src.basis, [MOVE, item["proposal"]])
            self.assertEqual(
                final["effect"]["restored_jobs"], item["effect"]["restored_jobs"]
            )
            self.assertEqual(final["effect"]["losses"], [])
            self.assertFalse(
                any(
                    x.get("line") == "L1" and x["kind"] == "move"
                    for x in final["actions"]
                )
            )
        # If only one piece moved on L2, only one of the two jobs can recover.
        partial = preview(src, src.basis, [{**MOVE, "qty": 1}])
        self.assertFalse(
            any(
                len(a.get("effect", {}).get("restored_jobs", [])) == 2
                for a in partial["actions"]
            )
        )

    def test_candidate_shows_unused_pieces_and_remaining_capacity_before_selection(
        self,
    ):
        from change_impact import analyze, load_snapshot, preview

        source = load_snapshot(ROOT / "samples/bearings.json")
        result = analyze(source)
        (choice,) = [a for a in result["actions"] if a["kind"] == "substitute"]
        effect = choice["effect"]
        self.assertEqual(effect["cost_minor"], 200)
        change = next(v for v in effect["stock_changes"] if v["part"] == "B-16")
        self.assertEqual(
            (change["before"]["idle_stock"], change["after"]["idle_stock"]), (3, 2)
        )
        (limit,) = effect["production_limits"]
        self.assertEqual(
            (limit["job"], limit["status"], limit["first_slot"]),
            ("A03", "late", "2027-01-15"),
        )
        self.assertEqual(
            effect, preview(source, source.basis, [choice["proposal"]])["effect"]
        )
        self.assertEqual(result["combinations"][0]["effect"]["production_limits"], [])
        pump = analyze(load_snapshot(ROOT / "samples/pump.json"))
        quote = next(
            a for a in pump["actions"] if a.get("proposal", {}).get("offer") == "Q-24"
        )
        seal = next(s for s in quote["effect"]["stock_changes"] if s["part"] == "SEAL")
        self.assertEqual(seal["after"]["unused_incoming"], 1)
        (move,) = analyze(load_snapshot(FIRST))["actions"]
        self.assertEqual(move["effect"]["unmodeled_jobs"], ["42"])

    def test_joint_offers_require_added_benefit_over_each_component(self):
        from change_impact import analyze, load_snapshot, preview

        source = load_snapshot(CASE)
        start = analyze(source)
        (joint,) = start["combinations"]
        self.assertCountEqual(joint["proposals"], BOTH)
        self.assertEqual(joint["effect"]["restored_jobs"], ["42", "43"])
        self.assertFalse(joint["effect"]["losses"])
        proof = preview(source, source.basis, joint["proposals"])
        self.assertEqual(proof["effect"], joint["effect"])
        self.assertEqual(proof["combinations"], [])
        self.assertEqual(analyze(load_snapshot(FIRST))["combinations"], [])
        self.assertEqual(
            analyze(load_snapshot(ROOT / "samples/pump.json"))["combinations"], []
        )

    def test_joint_route_and_substitution_cannot_overstate_net_recovery(self):
        from change_impact import analyze, load_snapshot, preview

        for name, expect in [
            ("erp/work-center", {"move", "route"}),
            ("bearings", {"move", "substitute"}),
        ]:
            src = load_snapshot(ROOT / "samples" / (name + ".json"))
            combos = analyze(src)["combinations"]
            self.assertTrue(
                any(
                    {action["type"] for action in item["proposals"]} == expect
                    for item in combos
                )
            )
            for option in combos:
                review = preview(src, src.basis, option["proposals"])
                self.assertEqual(review["effect"], option["effect"])
                self.assertFalse(option["effect"]["later_slots"])
                self.assertFalse(option["effect"]["losses"])
                self.assertFalse(option["effect"]["remaining_jobs"])

    def test_cross_order_preview_is_reversible(self):
        from change_impact import analyze, load_snapshot, preview

        expected = json.loads((CASE / "expected.json").read_text())
        source = load_snapshot(CASE)
        base = analyze(source)
        unchanged = copy.deepcopy(base)
        saved = preview(source, base["basis"], [MOVE])
        self.assertEqual([r["on_time"] for r in base["before"]], expected["before"])
        self.assertEqual([r["on_time"] for r in base["after"]], expected["proposed"])
        self.assertEqual(
            [r["on_time"] for r in saved["after"]], expected["move_l2_to_thursday"]
        )
        self.assertEqual(saved["after"][1]["allocations"][-1]["receipt"], "L2")
        self.assertEqual(saved["after"][2]["allocations"][-1]["receipt"], "L1")
        self.assertEqual(saved["effect"]["restored_jobs"], [])
        self.assertEqual(
            [
                (row["job"], row["earlier_supply"])
                for row in saved["effect"]["differences"]
            ],
            [
                ("42", [{"qty": 2, "from": "2027-01-15", "to": "2027-01-14"}]),
                ("43", [{"qty": 2, "from": "2027-01-18", "to": "2027-01-15"}]),
            ],
        )
        from change_impact.report import render

        sheet = render(saved, "43")
        self.assertIn("Job 42 · CLIP · 2 earlier", sheet)
        self.assertIn("Job 43 · CLIP · 2 earlier", sheet)
        self.assertIn("still late", sheet)
        both = preview(source, base["basis"], BOTH)
        self.assertEqual(
            [r["on_time"] for r in both["after"]], expected["move_l1_to_wednesday_also"]
        )
        self.assertEqual(both["effect"]["restored_jobs"], ["42", "43"])
        self.assertEqual(both["actions"], [])
        self.assertEqual(analyze(source), unchanged)
        self.assertEqual(base, unchanged)
        self.assertEqual(preview(source, base["basis"], []), unchanged)

    def test_displaced_job_has_earlier_path_and_line_evidence(self):
        from change_impact import analyze, load_snapshot

        result = analyze(load_snapshot(FIRST))
        (risk,) = result["findings"]
        self.assertEqual(
            (risk["state"], risk["job"], risk["late"], risk["unsourced"]),
            ("new", "42", 2, 0),
        )
        self.assertEqual(risk["drivers"], [{"job": "41", "delta": 2, "changes": [0]}])
        self.assertEqual(result["traces"][0]["after"], [5, 9])
        self.assertEqual(result["records"]["jobs"]["42"], 3)
        self.assertEqual(result["records"]["receipts"]["PO-72/1"], 2)
        self.assertEqual(result["actions"][0]["kind"], "move")
        self.assertEqual(result["actions"][0]["gain"], 2)

    def test_stale_when_even_an_unchanged_label_has_different_content(self):
        from change_impact import analyze, load_snapshot, preview, Snapshot, StaleReview

        original = load_snapshot(CASE)
        edited = original.document
        edited["plan"]["stock"]["CLIP"]["held"] += 1
        changed = Snapshot.from_document(edited)
        self.assertNotEqual(original.basis, changed.basis)
        with self.assertRaises(StaleReview):
            preview(changed, original.basis, [MOVE])
        self.assertEqual(analyze(original)["after"][0]["on_time"], 10)

    def test_split_receipt_does_not_create_supply(self):
        from change_impact import load_snapshot, preview

        src = load_snapshot(FIRST)
        action = {"type": "move", "line": "PO-72/1", "qty": 1, "usable": "2027-01-13"}
        decision = preview(src, src.basis, [action])
        last = decision["after"][1]
        self.assertEqual((last["on_time"], last["late"], last["unsourced"]), (3, 1, 0))
        self.assertEqual(
            [v["receipt"] for v in last["allocations"] if v["receipt"]],
            ["PO-72/1", "PO-72/1"],
        )
        for override in (
            {"qty": 0},
            {"qty": 3},
            {"qty": True},
            {"line": "unknown"},
            {"usable": "2027-01-16"},
            {"usable": "2027-01-32"},
        ):
            with self.subTest(override=override), self.assertRaises(ValueError):
                preview(src, src.basis, [{**action, **override}])
        with self.assertRaises(ValueError):
            preview(src, src.basis, [action, action, action])
