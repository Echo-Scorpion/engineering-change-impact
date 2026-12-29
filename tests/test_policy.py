"""Eligibility and ownership examples derived from the material ledger by hand."""

import unittest
from pathlib import Path

from change_impact import Snapshot, analyze, load_snapshot

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "examples/01-late-purchase"


def snapshot(**context):
    raw = load_snapshot(INPUT).document
    raw["context"] = {"plant": "West", "as_of": "2027-01-11", **context}
    return Snapshot(raw)


RULE = {
    "job": "41",
    "revision": "CART-B",
    "release": "R7",
    "plant": "West",
    "start": "2027-01-12",
    "until": "2027-02-01",
    "approved": True,
    "effective_on": "2027-01-12",
    "serials": ["0099", "0100"],
    "serial_from": "0100",
    "serial_through": "0149",
}


class Policy(unittest.TestCase):
    def test_omitting_serial_evidence_cannot_silently_expand_a_release(self):
        no_scope = {k: v for k, v in RULE.items() if not k.startswith("serial")}
        for invalid in (
            no_scope,
            {**no_scope, "all_units": 1},
            {**RULE, "all_units": True},
            {**no_scope, "all_units": False},
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(ValueError, "scope"),
            ):
                analyze(snapshot(effectivity=[invalid]))
        full = analyze(snapshot(effectivity=[{**no_scope, "all_units": True}]))
        self.assertEqual(full["findings"][0]["late"], 2)
        self.assertEqual(full["evidence"]["effectivity"][0]["adopt"], 2)

    def test_serial_split_applies_only_one_cart(self):
        r = analyze(snapshot(effectivity=[RULE]))
        self.assertEqual([x["required"] for x in r["before"]], [8, 4])
        self.assertEqual([x["required"] for x in r["after"]], [9, 4])
        self.assertEqual(r["findings"][0]["late"], 1)
        (row,) = r["evidence"]["effectivity"]
        self.assertEqual(
            (row["adopt"], row["keep"], row["applicable_serials"]), (1, 1, ["0100"])
        )
        self.assertEqual(r["changes"][0]["after"]["qty"], 3)
        self.assertEqual(r["traces"][0]["after"], [5, 9])

    def test_outside_release_keeps_old_revision(self):
        for changes in [
            {"plant": "Other"},
            {"approved": False},
            {"effective_on": "2027-01-11"},
            {"effective_on": "2027-02-01"},
            {"serials": ["0200", "0201"]},
        ]:
            with self.subTest(**changes):
                r = analyze(snapshot(effectivity=[{**RULE, **changes}]))
                self.assertFalse(r["changes"])
                self.assertEqual(r["evidence"]["effectivity"][0]["keep"], 2)
                self.assertFalse(r["actions"])

    def test_reject_ambiguous_applicability(self):
        for extra in (
            {"serials": ["0100", "0100"]},
            {"serials": ["0101"]},
            {"serials": ["100", "101"]},
            {"revision": "CART-C"},
            {"approved": 1},
        ):
            with self.subTest(**extra), self.assertRaises(ValueError):
                analyze(snapshot(effectivity=[{**RULE, **extra}]))
        with self.assertRaises(ValueError):
            analyze(snapshot(effectivity=[RULE, RULE]))

    def test_protected_stock_moves_the_shortage(self):
        protected = {"job": "42", "part": "CLIP", "qty": 4}
        r = analyze(snapshot(reservations=[protected]))
        self.assertEqual([v["on_time"] for v in r["after"]], [8, 4])
        self.assertEqual([(v["job"], v["late"]) for v in r["findings"]], [("41", 2)])
        self.assertEqual(r["actions"][0]["proposal"]["usable"], "2027-01-12")
        self.assertEqual(r["after"][1]["allocations"][0]["reserved"], True)
        for overrides in ({"qty": 13}, {"qty": 0}, {"job": "99"}, {"part": "OTHER"}):
            with self.subTest(**overrides), self.assertRaises(ValueError):
                analyze(snapshot(reservations=[{**protected, **overrides}]))

    def test_released_demand_does_not_free_an_unrelated_reservation(self):
        r = analyze(snapshot(reservations=[{"job": "42", "part": "CLIP", "qty": 6}]))
        self.assertEqual(r["after"][1]["on_time"], 4)
        self.assertEqual(r["after"][0]["on_time"], 6)
        self.assertEqual(r["evidence"]["reservations"][0]["unused_after"], 2)
        self.assertEqual(r["after"][0]["unsourced"], 2)
