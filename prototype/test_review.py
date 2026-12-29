"""Small, hand-calculated cases plus an independent check of the single-part rule."""

import copy
import itertools
import json
import unittest
from pathlib import Path

from review import review, unique_fields


def carts():
    return json.loads(Path(__file__).with_name("carts.json").read_text(encoding="utf-8"))


def coverage(line):
    return line["required"], line["on_time"], line["late"], line["unsourced"]


class BuildChange(unittest.TestCase):
    def setUp(self):
        self.data = carts()

    def test_unchanged_job_loses_coverage(self):
        original = copy.deepcopy(self.data)
        result = review(self.data)
        self.assertEqual(self.data, original)
        self.assertEqual(result, review(original))
        self.assertEqual(
            result["changes"],
            [
                {
                    "job": "41",
                    "slots": ["right", "fastener"],
                    "before": {"part": "CLIP", "qty": 4},
                    "after": {"part": "CLIP", "qty": 6},
                }
            ],
        )
        self.assertEqual(list(map(coverage, result["before"])), [(8, 8, 0, 0), (4, 4, 0, 0)])
        self.assertEqual(list(map(coverage, result["after"])), [(10, 10, 0, 0), (4, 2, 2, 0)])
        self.assertEqual(result["after"][1]["allocations"][-1]["receipt"], "PO-72/1")

    def test_equal_total_can_hide_two_assembly_changes(self):
        self.data["jobs"][0]["after"] = "CART-C"
        result = review(self.data)
        self.assertEqual(result["before"], result["after"])
        self.assertEqual(result["risks"], [])
        self.assertEqual([r["slots"][0] for r in result["changes"]], ["left", "right"])
        self.assertEqual([r["after"]["qty"] for r in result["changes"]], [2, 6])

    def test_distinguish_new_and_existing_shortfalls(self):
        self.assertEqual(
            review(self.data)["risks"],
            [
                {
                    "job": "42",
                    "part": "CLIP",
                    "same_revision": True,
                    "short_before": 0,
                    "short_after": 2,
                    "unsourced_before": 0,
                    "unsourced_after": 0,
                }
            ],
        )
        self.data["stock"]["CLIP"]["held"] = 3
        (risk,) = review(self.data)["risks"]
        self.assertEqual((risk["short_before"], risk["short_after"]), (1, 3))
        self.assertEqual((risk["unsourced_before"], risk["unsourced_after"]), (0, 1))

    def test_show_resolved_shortfall_when_part_was_removed(self):
        self.data["stock"]["PIN"] = {"on_hand": 0, "held": 0}
        self.data["assemblies"]["RAIL-B"]["fastener"] = ["PIN", 2]
        self.data["jobs"][0].update(before="CART-B", after="CART-A")
        (risk,) = review(self.data)["risks"]
        self.assertEqual(
            (risk["part"], risk["short_before"], risk["short_after"]), ("PIN", 4, 0)
        )
        self.assertFalse(risk["same_revision"])

    def test_split_receipt_and_missing_supply(self):
        self.data["receipts"][0]["qty"] = 1
        self.assertEqual(coverage(review(self.data)["after"][1]), (4, 2, 1, 1))
        self.data["receipts"].append(
            {"id": "PO-72/2", "qty": 1, "part": "CLIP", "usable": "2027-01-13"}
        )
        second = review(self.data)["after"][1]
        self.assertEqual(coverage(second), (4, 3, 1, 0))
        self.assertEqual(
            [use["receipt"] for use in second["allocations"]], [None, "PO-72/2", "PO-72/1"]
        )

    def test_same_day_is_usable(self):
        self.data["receipts"][0]["usable"] = "2027-01-13"
        self.assertEqual(coverage(review(self.data)["after"][1]), (4, 4, 0, 0))

    def test_earlier_need_gets_even_late_supply_first(self):
        self.data["stock"]["CLIP"]["held"] = 6
        self.data["jobs"].reverse()
        self.assertEqual(
            list(map(coverage, review(self.data)["after"])), [(10, 8, 2, 0), (4, 0, 0, 4)]
        )

    def test_ties_break_on_id(self):
        self.data["jobs"][0]["need"] = "2027-01-13"
        self.data["jobs"].reverse()
        self.assertEqual([line["job"] for line in review(self.data)["after"]], ["41", "42"])

    def test_replacement_never_draws_from_old_part(self):
        self.data["stock"]["PIN"] = {"on_hand": 3, "held": 1}
        self.data["assemblies"]["RAIL-B"]["fastener"] = ["PIN", 2]
        result = review(self.data)
        self.assertEqual(result["changes"][0]["after"]["part"], "PIN")
        self.assertEqual([row["part"] for row in result["after"]], ["CLIP", "PIN", "CLIP"])
        self.assertEqual(coverage(result["after"][1]), (4, 2, 0, 2))

    def test_add_and_remove_slots(self):
        self.data["assemblies"]["RAIL-B"] = {"tab": ["CLIP", 2]}
        result = review(self.data)
        self.assertIsNone(result["changes"][0]["after"])
        self.assertIsNone(result["changes"][1]["before"])
        self.assertEqual(result["before"], result["after"])

    def test_all_twelve_preview_choices(self):
        for rev, (units, usable) in itertools.product(
            "ABC", [(2, 15), (2, 13), (1, 15), (0, 0)]
        ):
            with self.subTest(revision=rev, count=units, day=usable):
                d = carts()
                d["jobs"][0]["after"] = "CART-" + rev
                if units:
                    d["receipts"][0].update(qty=units, usable=f"2027-01-{usable}")
                else:
                    d["receipts"].clear()
                got = list(map(coverage, review(d)["after"]))
                expected = {
                    (2, 15): (4, 2, 2, 0),
                    (2, 13): (4, 4, 0, 0),
                    (1, 15): (4, 2, 1, 1),
                    (0, 0): (4, 2, 0, 2),
                }
                self.assertEqual(
                    got,
                    [(10, 10, 0, 0), expected[units, usable]]
                    if rev == "B"
                    else [(8, 8, 0, 0), (4, 4, 0, 0)],
                )

    def test_compare_with_individual_clip_queue(self):
        # Enumerate individual clips by day, then slice into two fixed-size jobs.
        # The reference has no assembly graph, aggregation or mutable receipt pools.
        for stock, tue, wed, fri in itertools.product(range(16), range(4), range(4), range(4)):
            d = carts()
            d["stock"]["CLIP"] = {"on_hand": stock + 2, "held": 2}
            d["receipts"] = [
                {"id": str(day), "qty": n, "part": "CLIP", "usable": f"2027-01-{day}"}
                for day, n in [(15, fri), (13, wed), (12, tue)]
                if n
            ]
            queue = [0] * stock + [12] * tue + [13] * wed + [15] * fri
            expected = []
            for date, group, qty in [(12, queue[:10], 10), (13, queue[10:14], 4)]:
                ready = sum(t <= date for t in group)
                expected.append((qty, ready, len(group) - ready, qty - len(group)))
            self.assertEqual(
                list(map(coverage, review(d)["after"])), expected, (stock, tue, wed, fri)
            )

    def test_duplicate_fields_are_rejected_before_json_can_replace_them(self):
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            json.loads('{"left":1,"left":2}', object_pairs_hook=unique_fields)

    def test_missing_part_and_cycles(self):
        for child, error in [("UNKNOWN", "Unknown component"), ("CART-A", "Cycle")]:
            self.data["assemblies"]["RAIL-A"]["fastener"] = [child, 2]
            with self.assertRaisesRegex(ValueError, error):
                review(self.data)

    def test_overlarge_expansion_stops_before_materializing_paths(self):
        child = "CLIP"
        for level in range(15):
            name = f"PAIR-{level}"
            self.data["assemblies"][name] = {"left": [child, 1], "right": [child, 1]}
            child = name
        with self.assertRaisesRegex(ValueError, "Too many component paths"):
            review(self.data)

    def test_depth_limit_applies_to_shared_branches(self):
        child = "CLIP"
        for level in range(33):
            name = f"FRAME-{level}"
            self.data["assemblies"][name] = {"side": [child, 1]}
            child = name
        with self.assertRaisesRegex(ValueError, "depth limit"):
            review(self.data)

    def test_ambiguous_data_never_becomes_supply(self):
        for key in ["jobs", "receipts"]:
            bad = carts()
            bad[key].append(bad[key][0])
            with self.assertRaisesRegex(ValueError, "Duplicate ID"):
                review(bad)
        for qty in [True, 0, -1, 1.25, "2", None]:
            bad = carts()
            bad["receipts"][0]["qty"] = qty
            with self.assertRaisesRegex(ValueError, "Invalid unit count"):
                review(bad)
        for field, value in [
            ("usable", "2027-02-30"),
            ("usable", None),
            ("part", "MISSING"),
            ("unit", "box"),
        ]:
            bad = carts()
            bad["receipts"][0][field] = value
            with self.assertRaises(ValueError):
                review(bad)
        self.data["stock"]["CLIP"]["held"] = 15
        with self.assertRaisesRegex(ValueError, "Holds exceed"):
            review(self.data)


if __name__ == "__main__":
    unittest.main()
