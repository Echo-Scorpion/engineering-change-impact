"""Decode exact identifiers and preserve logical source records before planning."""

import csv
import io
import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

HEADERS = {
    "stock.csv": ("part", "on_hand", "held"),
    "assemblies.csv": ("parent", "slot", "child", "qty"),
    "jobs.csv": ("job_id", "need", "qty", "before", "after"),
    "receipts.csv": ("line_id", "part", "qty", "usable"),
}


@dataclass(frozen=True)
class Packet:
    plan: dict
    records: dict


class InvalidPacket(ValueError):
    """The two agreed, machine-readable input findings."""

    def __init__(self, code: str, *records: int, evidence=None):
        self.evidence = evidence or []
        self.finding = {
            "status": "invalid",
            "code": code,
            "file": "assemblies.csv",
            "records": sorted(records),
        }
        super().__init__(f"assemblies.csv records {sorted(records)} — {code}")


def rows(name: str, content: bytes, headers: tuple[str, ...]):
    try:
        stream = io.StringIO(content.decode("utf-8-sig"), newline="")
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if sorted(header) != sorted(headers):
            raise ValueError(f"{name} record 1 requires exactly {', '.join(headers)}")
        for number, fields in enumerate(reader, 2):
            if len(fields) != len(header):
                raise ValueError(
                    f"{name} record {number} has {len(fields)} fields, expected {len(header)}"
                )
            yield number, dict(zip(header, fields, strict=True))
    except (UnicodeError, csv.Error) as exc:
        raise ValueError(f"{name} cannot be read as UTF-8 CSV — {exc}") from exc


def count(text: str, where: str, *, allow_zero: bool = False) -> int:
    if not re.fullmatch(r"[0-9]+", text) or (not allow_zero and not int(text)):
        kind = "nonnegative" if allow_zero else "positive"
        raise ValueError(f"{where} requires a {kind} whole count")
    return int(text)


def unique(records, key, name, number):
    if key in records:
        raise ValueError(
            f"{name} records {records[key]} and {number} repeat ID {key!r}"
        )
    records[key] = number


def parse_csv(files: dict[str, bytes]) -> Packet:
    """Read a single captured set of exports. Validation of the graph stays in review()."""
    plan = {"stock": {}, "assemblies": {}, "jobs": [], "receipts": []}
    records = {table: {} for table in plan}
    component_rows = {}
    for name, header in HEADERS.items():
        for number, row in rows(name, files[name], header):
            where = f"{name} record {number}"
            if name == "stock.csv":
                part = row["part"]
                unique(records["stock"], part, name, number)
                stock = {
                    key: count(row[key], f"{where} {key}", allow_zero=True)
                    for key in ("on_hand", "held")
                }
                if stock["held"] > stock["on_hand"]:
                    raise ValueError(f"{where} held exceeds on_hand")
                plan["stock"][part] = stock
            elif name == "assemblies.csv":
                parent, slot = row["parent"], row["slot"]
                component_rows[number] = {"record": number, **row}
                positions = records["assemblies"].setdefault(parent, {})
                if slot in positions:
                    raise InvalidPacket(
                        "duplicate_slot",
                        positions[slot],
                        number,
                        evidence=[
                            component_rows[positions[slot]],
                            component_rows[number],
                        ],
                    )
                positions[slot] = number
                if not slot.strip():
                    raise ValueError(
                        f"{where} requires a stable slot. Which position is this?"
                    )
                plan["assemblies"].setdefault(parent, {})[slot] = [
                    row["child"],
                    count(row["qty"], where + " qty"),
                ]
            else:
                table, field = (
                    ("jobs", "job_id")
                    if name == "jobs.csv"
                    else ("receipts", "line_id")
                )
                key = row.pop(field)
                unique(records[table], key, name, number)
                plan[table].append(
                    {**row, "id": key, "qty": count(row["qty"], where + " qty")}
                )

    # Forward references are legal. Keep the referring record even after grouping by parent.
    known = plan["stock"].keys() | plan["assemblies"].keys()
    unknown = [
        records["assemblies"][parent][slot]
        for parent, slots in plan["assemblies"].items()
        for slot, (child, _) in slots.items()
        if child not in known
    ]
    if unknown:
        raise InvalidPacket(
            "unknown_child",
            *unknown,
            evidence=[component_rows[n] for n in sorted(unknown)[:20]],
        )
    return Packet(plan, records)


@contextmanager
def checked_packet(directory: str | Path):
    """Recheck the exact exports after the caller finishes its calculation."""
    files = {name: Path(directory) / name for name in HEADERS}
    captured = {name: path.read_bytes() for name, path in files.items()}
    try:
        yield parse_csv(captured)
    finally:
        for name, path in files.items():
            if path.read_bytes() != captured[name]:
                raise ValueError(
                    f"{name} changed during review. Finish the export and retry."
                )


def read_packet(directory: str | Path) -> Packet:
    with checked_packet(directory) as packet:
        return packet
