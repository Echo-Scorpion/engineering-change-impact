"""Reproduce a decision from an independent fixture without trusting its recorded totals."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from change_impact import Snapshot, StaleReview, analyze, load_snapshot, preview
from change_impact.snapshot import from_capture

ROOT = Path(__file__).resolve().parents[1]
PUMP = ROOT / "samples/pump.json"
CASE = ROOT / "samples/three-jobs"
SELECT = {"type": "substitute", "approval": "ALT-8", "qty": 2}


class Exchange(unittest.TestCase):
    def test_cli_withdraws_result_if_scenario_changes_during_restore(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from unittest.mock import patch
        from change_impact import restore, scenario
        from change_impact.cli import main

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "preview.json"
            path.write_text(json.dumps(scenario(analyze(load_snapshot(CASE)))))

            def replace_file(snapshot, saved):
                result = restore(snapshot, saved)
                path.write_bytes(b"{}")
                return result

            output = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            errors = io.StringIO()
            with (
                patch("change_impact.cli.restore", replace_file),
                redirect_stdout(output),
                redirect_stderr(errors),
                self.assertRaises(SystemExit),
            ):
                main([str(CASE), "--scenario", str(path)])
            self.assertIn("changed", errors.getvalue())
            self.assertEqual(output.buffer.getvalue(), b"")

    def test_previously_saved_policy_cannot_return_as_current_advice(self):
        from change_impact import compare, restore, scenario
        from change_impact.snapshot import digest, encode

        src = load_snapshot(CASE)
        legacy_basis = digest(b"whole-pieces/1\0" + encode(src.document))
        current = analyze(src)
        self.assertNotEqual(src.basis, legacy_basis)
        self.assertEqual(current["policy"], "whole-pieces/2")
        self.assertEqual(current["schema"], "change-impact.review/2")
        self.assertEqual(compare(src, src)["schema"], "change-impact.comparison/2")
        prior = {
            **current,
            "schema": "change-impact.review/1",
            "policy": "whole-pieces/1",
            "basis": legacy_basis,
        }
        with self.assertRaises(StaleReview):
            restore(src, prior)
        with self.assertRaises(StaleReview):
            restore(src, {**scenario(current), "basis": legacy_basis})

    def test_foreign_hierarchy_and_unchanged_service_job(self):
        source = load_snapshot(PUMP)
        review = analyze(source)
        self.assertEqual(review["mapping"], "equipment/1")
        self.assertEqual([c["slots"] for c in review["changes"]], [["outlet", "ring"]])
        self.assertEqual([c["required"] for c in review["after"]], [6, 2])
        (row,) = review["findings"]
        self.assertEqual((row["job"], row["late"], row["unsourced"]), ("72", 1, 1))
        self.assertEqual(review["traces"][0]["after"][0]["parent"], "PUMP-B")
        scenario = preview(source, source.basis, [SELECT])
        self.assertEqual(scenario["effect"]["restored_jobs"], ["72"])
        self.assertEqual(scenario["effect"]["remaining_jobs"], [])
        self.assertEqual(scenario["after"][0]["job"], "71")
        self.assertTrue(
            any(
                item.get("proposal") == SELECT and item["outcome"] == "effective"
                for item in review["actions"]
            )
        )

    def test_missing_or_ambiguous_positions_require_mapping(self):
        for value in ("inlet", None, ""):
            doc = json.loads(PUMP.read_bytes())
            slot = doc["recipes"][0]["components"][1]
            if value is None:
                del slot["position"]
            else:
                slot["position"] = value
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "PUMP-A.*position"),
            ):
                from_capture({"input.json": json.dumps(doc).encode()})

    def test_exact_saved_review_or_hold(self):
        from change_impact import restore, scenario

        src = load_snapshot(CASE)
        saved = preview(
            src,
            src.basis,
            [{"type": "move", "qty": 2, "line": "L2", "usable": "2027-01-14"}],
        )
        self.assertEqual(restore(src, saved), saved)
        self.assertEqual(restore(Snapshot(src.document), scenario(saved)), saved)
        self.assertEqual(scenario(saved)["schema"], "change-impact.scenario/1")
        for key in ("effect", "actions", "evidence", "policy", "scenario_id"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "reproduce"):
                restore(src, {**saved, key: None})
        with self.assertRaises(ValueError):
            restore(src, {**scenario(saved), "actions": None})
        for key, value in [
            ("mapping", "revised/2"),
            ("context", {"as_of": "2027-01-10", "plant": "N"}),
            ("sources", {}),
        ]:
            with self.subTest(key=key), self.assertRaises(StaleReview):
                restore(Snapshot({**src.document, key: value}), saved)

    def test_cli_round_trip_checks_both_stale_and_modified(self):
        def call(*args, success=True):
            result = subprocess.run(
                [sys.executable, "-B", ROOT / "app.py", *args],
                capture_output=True,
                timeout=30,
            )
            if success:
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(b"Traceback", result.stderr)

        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder) / "initial source.json"
            saved = Path(folder) / "result.json"
            change = Path(folder) / "what if.json"
            snapshot.write_text(json.dumps(call(PUMP, "--snapshot")))
            self.assertEqual(call(snapshot, "--explain"), call(PUMP, "--explain"))
            change.write_text(
                json.dumps(
                    {
                        "schema": "change-impact.scenario/1",
                        "basis": load_snapshot(snapshot).basis,
                        "actions": [SELECT],
                    }
                )
            )
            result = call(snapshot, "--scenario", change)
            saved.write_text(json.dumps(result))
            self.assertEqual(call(PUMP, "--check", saved), result)
            call(CASE, "--check", saved, success=False)
            result["after"][0]["required"] = 1000
            saved.write_text(json.dumps(result))
            call(PUMP, "--check", saved, success=False)
