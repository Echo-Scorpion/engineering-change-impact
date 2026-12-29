"""Build an offline application and a rebuildable local source bundle with no dependencies."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
APP = "change-impact.pyz"
BUNDLE = "engineering-change-impact.zip"
EPOCH = (2020, 1, 1, 0, 0, 0)
MODULES = """__init__ __main__ analysis capacity cli csv_input decision equipment evidence
           exchange history options planning policy receiving report server snapshot validation"""
WEB = "index.html app.js forms.js views.js style.css report.css mark.svg"
CASES = """01-late-purchase 02-same-day 03-paths-cancel 04-partial-order 05-duplicate-slot
         06-unknown-part 07-text-identities"""
CSV = "stock assemblies jobs receipts"
TESTS = """alternatives capacity csv exchange guardrails history package policy receiving
         records replay report scheduling server workload"""
RUNTIME = [
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY.md",
    "prototype/review.py",
    "prototype/carts.json",
    *(f"change_impact/{name}.py" for name in MODULES.split()),
    *(f"change_impact/web/{file}" for file in WEB.split()),
]
SOURCE = [
    "README.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "SPEC.md",
    "Review.cmd",
    "app.py",
    "verify.py",
    "docs/buyer.png",
    "docs/guide.md",
    "docs/interchange.md",
    "docs/verification.md",
    "tools/__init__.py",
    "tools/package.py",
    "tools/check.py",
    "tools/proof.py",
    "prototype/README.md",
    "prototype/test_review.py",
    "package.json",
    "package-lock.json",
    "tests/browser.cjs",
    *(f"tests/test_{name}.py" for name in TESTS.split()),
    *(f"examples/{case}/{name}.csv" for case in CASES.split() for name in CSV.split()),
    *(f"expected/{case}.json" for case in CASES.split()),
    *(f"samples/three-jobs/{name}.csv" for name in CSV.split()),
    "samples/three-jobs/expected.json",
    "samples/pump.json",
    "samples/bearings.json",
    *(
        f"samples/erp/{name}.json"
        for name in "earlier serial-split protected inspection cleared work-center".split()
    ),
]


def _read(root, names):
    result = {}
    for name in names:
        path = root / name
        if (
            path.resolve() != path
            or not path.is_relative_to(root)
            or not path.is_file()
            or name in result
        ):
            raise ValueError(f"Missing, linked or duplicate release file {name}")
        result[name] = path.read_bytes()
    return result


def _zip(entries):
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_STORED) as archive:
        for name, value in sorted(entries.items()):
            entry = ZipInfo(name, EPOCH)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, value)
    return buf.getvalue()


def artifacts(root=ROOT):
    root = Path(root).resolve(strict=True)
    runtime = _read(root, RUNTIME)
    executable = _zip(
        {
            **runtime,
            "__main__.py": b"from change_impact.cli import main\nraise SystemExit(main())\n",
            "prototype/__init__.py": b"",
        }
    )
    bundle = {**runtime, **_read(root, SOURCE), APP: executable}
    manifest = {
        "schema": "change-impact.manifest/1",
        "files": {k: sha256(v).hexdigest() for k, v in bundle.items()},
    }
    bundle["MANIFEST.json"] = (
        json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    ).encode()
    out = {APP: executable, BUNDLE: _zip(bundle)}
    out["SHA256SUMS.txt"] = "".join(
        f"{sha256(v).hexdigest()}  {k}\n" for k, v in out.items()
    ).encode()
    return out


def write(directory):
    data = artifacts()
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in data.items():
        destination = directory / name
        if destination.is_symlink() or (
            destination.exists() and destination.read_bytes() != content
        ):
            raise ValueError(
                f"Choose a new output folder to preserve the existing {name}"
            )
    for name, content in data.items():
        destination = directory / name
        if not destination.exists():
            with destination.open("xb") as out:
                out.write(content)
        if destination.read_bytes() != content:
            raise OSError(f"Package did not verify after writing {name}")
    return data["SHA256SUMS.txt"].decode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path("dist"))
    try:
        print(write(parser.parse_args().directory), end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
