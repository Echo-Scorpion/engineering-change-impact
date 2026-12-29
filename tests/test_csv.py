"""Exercise the real command with a modified packet, in a directory containing spaces."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CsvDecisions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="change review ")
        self.addCleanup(temp.cleanup)
        self.packet = Path(temp.name)
        shutil.copytree(ROOT / "examples/02-same-day", self.packet, dirs_exist_ok=True)

    def invoke(self):
        return subprocess.run(
            [sys.executable, str(ROOT / "app.py"), str(self.packet)],
            cwd=self.packet,
            capture_output=True,
            timeout=30,
        )

    def test_wednesday_to_thursday(self):
        line = self.packet / "receipts.csv"
        line.write_bytes(line.read_bytes().replace(b"2027-01-13", b"2027-01-14"))
        before = {p.name: p.read_bytes() for p in self.packet.iterdir()}
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        decision = json.loads(result.stdout)
        self.assertEqual(
            decision["late_lines"],
            [
                {
                    "job": "42",
                    "part": "CLIP",
                    "receipt": "PO-72/1",
                    "qty": 2,
                    "need": "2027-01-13",
                    "usable": "2027-01-14",
                }
            ],
        )
        self.assertEqual(decision["risks"][0]["unsourced_after"], 0)
        self.assertEqual(
            before, {p.name: p.read_bytes() for p in self.packet.iterdir()}
        )
