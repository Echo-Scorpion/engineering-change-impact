import copy
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from prototype.review import review
from change_impact.cli import main
from change_impact.csv_input import HEADERS, InvalidPacket, parse_csv, read_packet
from change_impact.decision import project

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/01-late-purchase"


class Records(unittest.TestCase):
    def setUp(self):
        self.files = {name: (CASE / name).read_bytes() for name in HEADERS}

    def test_csv_contract_withdraws_a_result_if_export_changes_during_review(self):
        with TemporaryDirectory() as folder:
            for name, content in self.files.items():
                (Path(folder) / name).write_bytes(content)

            def replace_export(plan):
                answer = review(plan)
                (Path(folder) / "stock.csv").write_bytes(
                    self.files["stock.csv"].replace(b"14,2", b"14,0")
                )
                return answer

            engine = Mock(side_effect=replace_export)
            output = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            errors = io.StringIO()
            with (
                redirect_stdout(output),
                redirect_stderr(errors),
                self.assertRaises(SystemExit) as stopped,
            ):
                main([folder], engine=engine)
            self.assertNotEqual(stopped.exception.code, 0)
            self.assertIn("changed", errors.getvalue())
            self.assertEqual(output.buffer.getvalue(), b"")
            engine.assert_called_once()

    def test_repeated_child_has_independent_paths_and_references(self):
        packet = read_packet(CASE)
        self.assertEqual(
            packet.plan, json.loads((ROOT / "prototype/carts.json").read_text())
        )
        self.assertEqual(
            packet.records["assemblies"]["CART-A"], {"left": 2, "right": 3}
        )
        plan = packet.plan
        plan["assemblies"]["CART-B"]["left"] = ["RAIL-B", 1]
        result = review(plan)
        self.assertEqual(
            [c["slots"] for c in result["changes"]],
            [["left", "fastener"], ["right", "fastener"]],
        )
        self.assertEqual(result["after"][0]["required"], 12)
        self.assertEqual(result["after"][1]["unsourced"], 2)

    def test_exact_contract_one_call_per_valid_input(self):
        for case in sorted((ROOT / "examples").iterdir()):
            with self.subTest(case=case.name):
                sink = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
                engine = Mock(wraps=review)
                with redirect_stdout(sink):
                    self.assertEqual(main([str(case)], engine=engine), 0)
                expected = json.loads(
                    (ROOT / "expected" / (case.name + ".json")).read_bytes()
                )
                self.assertEqual(json.loads(sink.buffer.getvalue()), expected)
                self.assertEqual(engine.call_count, int(expected["status"] == "ok"))

    def test_duplicate_multiline_record_is_numbered_logically(self):
        self.files["assemblies.csv"] = (
            b"parent,slot,child,qty\r\n"
            b'A,"left\nside",CLIP,1\r\nA,right,CLIP,1\r\nA,right,CLIP,1\r\n'
        )
        with self.assertRaises(InvalidPacket) as err:
            parse_csv(self.files)
        self.assertEqual(err.exception.finding["records"], [3, 4])

    def test_quoted_unicode_id_and_reordered_header(self):
        self.files["receipts.csv"] = (
            '\ufeffpart,usable,qty,line_id\nCLIP,2027-01-15,2,"Å,004"\n'.encode()
        )
        self.assertEqual(parse_csv(self.files).plan["receipts"][0]["id"], "Å,004")

    def test_malformed_data_stops_before_planning(self):
        for name, content, error in [
            ("stock.csv", b"part,on_hand,held,held\nP,1,1,1", "record 1"),
            ("stock.csv", b"part,on_hand,held\nP,1,2", "exceeds"),
            ("stock.csv", b"part,on_hand,held\nP,1_000,0", "whole"),
            ("stock.csv", b"part,on_hand,held\nP,2,0\nP,3,0", "repeat"),
            ("stock.csv", b"part,on_hand,held\nP,1", "fields"),
            ("stock.csv", b"part,on_hand,held\n\xff,1,0", "UTF-8"),
            ("assemblies.csv", b"parent,slot,child,qty\nA,,CLIP,1", "position"),
            ("jobs.csv", self.files["jobs.csv"].rstrip() + b'\n"unfinished,', "CSV"),
        ]:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                parse_csv({**self.files, name: content})

    def test_projection_keeps_resolved_risks_and_only_proposed_late_lines(self):
        plan = parse_csv(self.files).plan
        plan["jobs"][0].update(before="CART-B", after="CART-A")
        result = review(plan)
        saved = copy.deepcopy(result)
        answer = project(result)
        self.assertEqual(result, saved)
        self.assertEqual(answer["risks"][0]["short_before"], 2)
        self.assertEqual(answer["risks"][0]["short_after"], 0)
        self.assertEqual(answer["late_lines"], [])
