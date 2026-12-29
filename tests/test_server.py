"""Exercise the actual localhost boundary without a browser or network dependency."""

import base64
import json
import shutil
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Workbench(unittest.TestCase):
    def test_ambiguity_returns_source_evidence_without_recommendations(self):
        data = {
            p.name: base64.b64encode(p.read_bytes()).decode()
            for p in (ROOT / "examples/05-duplicate-slot").glob("*.csv")
        }
        status, error = self.request(payload={"files": data})
        self.assertEqual(status, 422)
        rows = error["evidence"]
        self.assertEqual(
            [entry["record"] for entry in rows], error["finding"]["records"]
        )
        self.assertEqual(rows[0]["parent"], rows[1]["parent"])
        self.assertEqual(rows[0]["slot"], rows[1]["slot"])
        self.assertNotIn("actions", error)

    @classmethod
    def setUpClass(cls):
        from change_impact.server import create_server

        cls.folder = tempfile.TemporaryDirectory()
        cls.source = Path(cls.folder.name) / "saved input with spaces"
        shutil.copytree(ROOT / "examples/01-late-purchase", cls.source)
        cls.server = create_server(cls.source)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(10)
        cls.server.server_close()
        cls.folder.cleanup()

    def request(self, path="/api/review", payload=None, method=None, headers=None):
        conn = HTTPConnection(*self.server.server_address, timeout=20)
        try:
            body = json.dumps(payload).encode("utf8") if payload is not None else None
            conn.request(
                method or ("POST" if body else "GET"),
                path,
                body,
                {"Content-Type": "application/json", **(headers or {})},
            )
            response = conn.getresponse()
            data = response.read()
            self.assertIn("no-store", response.getheader("Cache-Control", ""))
            if "application/json" in response.getheader("Content-Type", ""):
                data = json.loads(data)
            return response.status, data
        finally:
            conn.close()

    def test_loopback_assets_and_restricted_routes(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ("/", "/app.js", "/style.css", "/report.css"):
            status, body = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertGreater(len(body), 100)
        for path in (
            "/../prototype/carts.json",
            "/input.json",
            "/api/save",
            "/api/orders",
        ):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request("/", headers={"Host": "example.invalid"})[0], 403)
        self.assertEqual(
            self.request(payload={}, headers={"Origin": "https://example.invalid"})[0],
            403,
        )
        self.assertEqual(
            self.request(payload={}, headers={"Content-Type": "text/plain"})[0], 415
        )
        self.assertGreaterEqual(self.request(method="PUT")[0], 400)
        self.assertEqual(self.request(payload={"path": "other"})[0], 422)

    def test_load_preview_undo_reload_and_recover(self):
        before = {p.name: p.read_bytes() for p in self.source.iterdir()}
        status, original = self.request()
        self.assertEqual(status, 200)
        r = original["result"]
        self.assertTrue(original["watched"])
        self.assertEqual(r["basis"], self.request("/api/basis")[1]["basis"])
        action = r["actions"][0]["proposal"]
        payload = {"basis": r["basis"], "actions": [action]}
        status, review = self.request(payload=payload)
        self.assertEqual(status, 200)
        self.assertEqual(review["result"]["effect"]["restored_jobs"], ["42"])
        self.assertEqual(self.request(payload={**payload, "actions": []})[1], original)
        self.assertEqual(self.request(payload={"actions": [action]})[0], 422)
        self.assertEqual(
            self.request(payload={**payload, "actions": [{**action, "qty": 6}]})[0], 422
        )
        self.assertEqual(self.request()[1], original)
        self.assertEqual(
            before, {p.name: p.read_bytes() for p in self.source.iterdir()}
        )
        self.assertEqual(self.request(payload={"saved": review["result"]})[1], review)

    def test_mutation_during_or_after_review_returns_no_decision(self):
        change = self.source / "stock.csv"
        old = change.read_bytes()
        r = self.request()[1]["result"]
        original = {"basis": r["basis"], "actions": []}
        try:
            from change_impact.server import preview

            def interrupted(*args):
                result = preview(*args)
                change.write_bytes(old.replace(b"14,", b"13,"))
                return result

            with patch("change_impact.server.preview", interrupted):
                self.assertEqual(self.request(payload=original)[0], 409)
            status, error = self.request(payload=original)
            self.assertEqual(status, 409)
            self.assertNotIn("result", error)
            self.assertNotIn("actions", error)
            self.assertEqual(self.request("/api/report", original)[0], 409)
            change.write_bytes(b"wrong")
            self.assertEqual(self.request()[0], 422)
            self.assertEqual(self.request("/api/basis")[0], 422)
        finally:
            change.write_bytes(old)
        self.assertEqual(self.request()[1]["result"], r)

    def test_detached_import_and_rejected_positions(self):
        def content(path):
            return base64.b64encode(path.read_bytes()).decode()

        data = {"files": {"input.json": content(ROOT / "samples/bearings.json")}}
        status, imported = self.request(payload=data)
        self.assertEqual(status, 200)
        self.assertFalse(imported["watched"])
        self.assertEqual(imported["result"]["mapping"], "equipment/1")
        self.assertNotEqual(
            self.request()[1]["result"]["basis"], imported["result"]["basis"]
        )
        ambiguous = {
            p.name: content(p)
            for p in (ROOT / "examples/05-duplicate-slot").glob("*.csv")
        }
        status, invalid = self.request(payload={"files": ambiguous})
        self.assertEqual(status, 422)
        self.assertEqual(invalid["finding"]["code"], "duplicate_slot")
        self.assertNotIn("result", invalid)
        self.assertNotIn(str(ROOT), json.dumps(invalid))

    def test_report_and_history_endpoints(self):
        source = self.request()[1]
        body = {
            "basis": source["result"]["basis"],
            "actions": [],
            "job": "42",
            "part": "CLIP",
        }
        status, sheet = self.request("/api/report", body)
        self.assertEqual(status, 200)
        self.assertIn(b"PO-72/1", sheet)
        self.assertIn(b"assemblies.csv", sheet)
        status, history = self.request(
            "/api/compare", {"basis": body["basis"], "previous": source["snapshot"]}
        )
        self.assertEqual(status, 200)
        self.assertFalse(history["superseded"])
