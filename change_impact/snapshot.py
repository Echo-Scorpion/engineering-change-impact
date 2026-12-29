"""Capture a byte-stable, portable review basis. Never update input documents."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from prototype.review import label, require, unique_fields, validate

from .csv_input import HEADERS, parse_csv
from . import equipment
from .validation import fields

SCHEMA = "change-impact.snapshot/1"
RULES = "whole-pieces/2"
MAX_BYTES = 16 * 1024 * 1024


class StaleReview(ValueError):
    """The evidence that supported a previous review has been superseded."""


def encode(value):
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _invalid_number(value):
    raise ValueError(f"Use whole units and integer minor currency amounts, got {value}")


def decode(content):
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")
    return json.loads(
        content,
        object_pairs_hook=unique_fields,
        parse_constant=_invalid_number,
        parse_float=_invalid_number,
    )


def _verify_records(records, plan):
    fields(records, "stock assemblies jobs receipts", where="records")
    for key, lookup in records.items():
        expected = plan[key]
        if isinstance(expected, list):
            expected = {r["id"] for r in expected}
        require(
            isinstance(lookup, dict) and set(lookup) == set(expected),
            f"{key} evidence does not match its data",
        )
        numbers = list(lookup.values())
        if key == "assemblies":
            numbers = []
            for name, positions in lookup.items():
                require(
                    isinstance(positions, dict)
                    and set(positions) == set(expected[name]),
                    f"Missing slot evidence for {name}",
                )
                numbers.extend(positions.values())
        require(
            all(type(n) is int and n >= 2 for n in numbers)
            and len(set(numbers)) == len(numbers),
            f"Ambiguous {key} record numbers",
        )


@dataclass(frozen=True, init=False)
class Snapshot:
    """Public values are detached copies. Exact inputs and policy identify this review."""

    _data: bytes
    basis: str

    def __init__(self, document):
        raw = encode(document)
        data = decode(raw)
        fields(data, "schema plan", "context records sources mapping", where="snapshot")
        require(data["schema"] == SCHEMA, f"Expected {SCHEMA}")
        validate(data["plan"])
        if "records" in data:
            _verify_records(data["records"], data["plan"])
        require(isinstance(data.get("context", {}), dict), "context must be an object")
        label(data.get("mapping", "direct/1"))
        sources = data.get("sources", {})
        require(isinstance(sources, dict), "sources must contain source fingerprints")
        for name, identity in sources.items():
            label(name)
            require(
                isinstance(identity, str)
                and len(identity) == 64
                and all(c in "0123456789abcdef" for c in identity),
                f"Bad source identity {name}",
            )
        object.__setattr__(self, "_data", raw)
        object.__setattr__(self, "basis", digest(RULES.encode() + b"\0" + raw))

    @classmethod
    def from_document(cls, document):
        return cls(document)

    @property
    def document(self):
        return decode(self._data)

    def check(self, basis):
        if self.basis != basis:
            raise StaleReview(
                "The review inputs or policy changed. Discard this preview and reload the source."
            )


def _read(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Expected a regular local file for {path.name!r}")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, f"{path.name} exceeds the 16 MiB review limit")
    return data


def capture(path):
    """Require two identical reads to avoid mixing versions during a local refresh."""
    path = Path(path)
    paths = {n: path / n for n in HEADERS} if path.is_dir() else {"input.json": path}
    content = {key: _read(file) for key, file in paths.items()}
    for key, file in paths.items():
        if _read(file) != content[key]:
            raise StaleReview(
                "Export changed during reading. Finish the export and reload."
            )
    return content


def from_capture(files):
    if "input.json" in files:
        require(len(files) == 1, "Select one JSON document only")
        raw = files["input.json"]
        document = decode(raw)
        if isinstance(document, dict) and document.get("schema") == equipment.SCHEMA:
            return Snapshot(
                {
                    "schema": SCHEMA,
                    "mapping": "equipment/1",
                    "sources": {"equipment": digest(raw)},
                    "plan": equipment.equipment_plan(document),
                    "context": document.get("context", {}),
                }
            )
        if isinstance(document, dict) and "schema" not in document:
            document = {
                "schema": SCHEMA,
                "plan": document,
                "mapping": "legacy-json/1",
                "sources": {"plan": digest(raw)},
            }
        return Snapshot(document)

    require(set(files) == set(HEADERS), "Select all four CSV exports")
    packet = parse_csv(files)
    return Snapshot(
        {
            "schema": SCHEMA,
            "plan": packet.plan,
            "mapping": "four-csv/1",
            "records": packet.records,
            "sources": {k: digest(v) for k, v in files.items()},
        }
    )


def load_snapshot(path: str | Path) -> Snapshot:
    """Read a four-file directory, the original JSON plan or a versioned snapshot."""
    return from_capture(capture(path))
