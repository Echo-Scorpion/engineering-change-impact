import unittest
from pathlib import Path

from change_impact import Snapshot, load_snapshot, analyze, preview, restore

ROOT = Path(__file__).resolve().parents[1]
MOVE = {
    "type": "move",
    "line": "PO-72/1",
    "qty": 2,
    "usable": "2027-01-13",
    "premium_minor": 1000,
}
TEAM = {"type": "route", "route": "Cover-1"}


def plan():
    return load_snapshot(ROOT / "samples/erp/work-center.json")


class Scheduling(unittest.TestCase):
    def test_route_must_remain_approved_on_its_real_capacity_day(self):
        doc = plan().document
        ctx = doc["context"]
        ctx["routes"][0]["until"] = "2027-01-14"
        ctx["operations"][0]["due"] = "2027-01-14"
        ctx["resources"][0]["days"]["2027-01-14"] = 60
        ctx["resources"][2]["days"] = {"2027-01-14": 30}
        doc["plan"]["receipts"][0]["usable"] = "2027-01-14"
        src = Snapshot(doc)
        (route,) = [x for x in analyze(src)["actions"] if x["kind"] == "route"]
        self.assertEqual(route["outcome"], "blocked")
        self.assertNotIn("proposal", route)
        external = {
            "type": "slots",
            "provider": "Fixture",
            "days": {"42": "2027-01-14"},
        }
        for actions in ([TEAM], [TEAM, external]):
            with (
                self.subTest(actions=actions),
                self.assertRaisesRegex(ValueError, "Route unavailable"),
            ):
                preview(src, src.basis, actions)
        ctx["routes"][0]["until"] = "2027-01-15"
        valid = Snapshot(doc)
        result = preview(valid, valid.basis, [TEAM, external])
        self.assertEqual(result["effect"]["production_restored"], ["42"])
        self.assertEqual(result["effect"]["net_avoided_minor"], 9500)

    def test_bench_needs_staff_and_is_costed_only_after_joint_replay(self):
        src = plan()
        early = preview(src, src.basis, [MOVE])
        (task,) = early["evidence"]["production"]
        self.assertEqual(task["first_slot"], "2027-01-15")
        self.assertEqual(
            task["limits"][0], {"day": "2027-01-13", "resources": ["Technician"]}
        )
        self.assertEqual(early["effect"]["break_even_minor"], 0)
        self.assertEqual(early["effect"]["net_avoided_minor"], -1000)
        (option,) = [x for x in early["actions"] if x["kind"] == "route"]
        self.assertEqual(option["outcome"], "effective")
        self.assertEqual(option["effect"]["cost_minor"], 2500)
        self.assertEqual(option["effect"]["production_restored"], ["42"])
        both = preview(src, src.basis, [MOVE, TEAM])
        self.assertEqual(both["effect"]["cost_minor"], 3500)
        self.assertEqual(both["effect"]["net_avoided_minor"], 8500)
        self.assertEqual(both["evidence"]["production"][0]["first_slot"], "2027-01-13")
        self.assertEqual(both["effect"]["restored_jobs"], ["42"])
        with self.assertRaisesRegex(ValueError, "one route"):
            preview(src, src.basis, [TEAM, TEAM])

    def test_unapproved_and_unsuitable_routes_are_unavailable(self):
        for change in (
            {"approved": False},
            {"revision": "CART-B"},
            {"until": "2027-01-13"},
            {"plant": "Other"},
        ):
            doc = plan().document
            doc["context"]["routes"][0].update(change)
            src = Snapshot(doc)
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "unavailable"),
            ):
                preview(src, src.basis, [TEAM])

    def test_external_candidate_must_fit_all_resources_and_dates(self):
        from change_impact import planning_request

        src = plan()
        request = planning_request(src, src.basis, [MOVE, TEAM])
        self.assertEqual(request["schema"], "change-impact.planning/1")
        self.assertEqual(request["operations"][0]["material_day"], "2027-01-13")
        allocation = {
            "type": "slots",
            "provider": "Independent planner",
            "days": {"42": "2027-01-13"},
        }
        saved = {
            "schema": "change-impact.scenario/1",
            "basis": request["basis"],
            "actions": request["scenario"] + [allocation],
        }
        data = restore(src, saved)
        self.assertEqual(data["evidence"]["production"][0]["first_slot"], "2027-01-13")
        self.assertEqual(data["evidence"]["provider"], "Independent planner")
        for bad in (
            [MOVE, allocation],
            [TEAM, allocation],
            [MOVE, TEAM, {**allocation, "days": {}}],
            [MOVE, TEAM, {**allocation, "days": {"42": "2027-01-10"}}],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                preview(src, src.basis, bad)
        with self.assertRaises(ValueError):
            restore(src, {**saved, "basis": "stale"})

    def test_resequence_cannot_hide_displacement_beyond_last_slot(self):
        src = plan()
        doc = src.document
        ctx = doc["context"]
        ctx.pop("routes")
        ctx["resources"] = [{"id": "Bench", "days": {"2027-01-13": 60}}]
        ctx["operations"] = [
            {"job": k, "resource": "Bench", "minutes": 60, "due": "2027-01-13"}
            for k in ("41", "42")
        ]
        doc["plan"]["stock"]["CLIP"]["on_hand"] += 2
        src = Snapshot(doc)
        baseline = analyze(src)
        self.assertEqual(baseline["evidence"]["production"][0]["job"], "41")
        new = preview(src, src.basis, [{"type": "sequence", "order": ["42", "41"]}])
        self.assertEqual(new["effect"]["production_displaced"], ["41"])
        self.assertEqual(new["effect"]["production_restored"], ["42"])
        self.assertIsNone(new["effect"]["break_even_minor"])
        with self.assertRaisesRegex(ValueError, "capacity"):
            preview(
                src,
                src.basis,
                [
                    {
                        "type": "slots",
                        "provider": "Solver",
                        "days": {"41": "2027-01-13", "42": "2027-01-13"},
                    }
                ],
            )
