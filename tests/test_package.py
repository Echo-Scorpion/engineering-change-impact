"""The offline artifacts must be repeatable, isolated and limited to public files."""

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Package(unittest.TestCase):
    def test_license_and_version_travel_with_the_program(self):
        from change_impact import __license__, __version__
        from tools.package import APP, BUNDLE, artifacts

        release = artifacts(ROOT)
        metadata = json.loads((ROOT / "package.json").read_bytes())
        self.assertEqual(metadata["version"], __version__)
        self.assertEqual(metadata["license"], __license__)
        self.assertEqual(__license__, "Apache-2.0")
        for name in (APP, BUNDLE):
            with self.subTest(name=name), zipfile.ZipFile(io.BytesIO(release[name])) as z:
                for path in ("LICENSE", "NOTICE", "THIRD_PARTY.md"):
                    self.assertEqual(z.read(path), (ROOT / path).read_bytes())
                self.assertIn(b"Copyright 2026 Echo-Scorpion", z.read("NOTICE"))
                self.assertEqual(
                    hashlib.sha256(z.read("LICENSE")).hexdigest(),
                    "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
                )

    def test_distribution_is_reproducible_and_excludes_unrelated_files(self):
        from tools.package import artifacts

        one = artifacts(ROOT)
        self.assertEqual(one, artifacts(ROOT))
        archive = zipfile.ZipFile(io.BytesIO(one["engineering-change-impact.zip"]))
        names = set(archive.namelist())
        self.assertTrue(
            {
                "change-impact.pyz",
                "README.md",
                "verify.py",
                "docs/buyer.png",
                "package-lock.json",
                "tests/browser.cjs",
                "samples/bearings.json",
                "examples/01-late-purchase/jobs.csv",
            }
            <= names
        )
        for name in names:
            self.assertTrue(
                not name.startswith(("/", ".", "work", "local-data"))
                and ".." not in name
            )
            self.assertNotIn("__pycache__", name)
        manifest = json.loads(archive.read("MANIFEST.json"))
        self.assertEqual(set(manifest["files"]), names - {"MANIFEST.json"})
        for name, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), digest)
        self.assertEqual(archive.read("change-impact.pyz"), one["change-impact.pyz"])
        with tempfile.TemporaryDirectory() as folder:
            archive.extractall(folder)
            copy = Path(folder)
            (copy / "change_impact" / "local_export.json").write_text("Private example")
            (copy / "examples" / "test-do-not-ship.txt").write_text("Ignore")
            (copy / "docs" / "draft.md").write_text("Ignore")
            (copy / "tests" / "test_local.py").write_text("Ignore")
            (copy / "samples" / "extra.csv").write_text("Ignore")
            self.assertEqual(one, artifacts(copy))
            (copy / "change-impact.pyz").unlink()
            (copy / "prototype" / "review.py").unlink()
            with self.assertRaises((ValueError, OSError)):
                artifacts(copy)

    def test_isolated_zipapp_works_in_an_empty_working_directory(self):
        from tools.package import artifacts

        with tempfile.TemporaryDirectory(prefix="empty app ") as folder:
            path = Path(folder)
            target = path / "review app.pyz"
            target.write_bytes(artifacts(ROOT)["change-impact.pyz"])
            for option in ("--explain", "--report"):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        target,
                        ROOT / "examples/01-late-purchase",
                        option,
                    ],
                    cwd=folder,
                    capture_output=True,
                    timeout=45,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                if option == "--explain":
                    self.assertEqual(
                        json.loads(result.stdout)["findings"][0]["job"], "42"
                    )
                else:
                    self.assertIn(b"PO-72/1", result.stdout)
            self.assertEqual(list(path.iterdir()), [target])
