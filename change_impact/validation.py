"""Format checks shared by the portable review and scenario APIs."""

from datetime import date
from prototype.review import label, require, units


def fields(value, required: str, optional: str = "", *, where="record"):
    require(isinstance(value, dict), f"{where} must be an object")
    keys = set(required.split())
    missing = keys - value.keys()
    extra = value.keys() - keys - set(optional.split())
    require(not missing, f"{where} needs {', '.join(sorted(missing))}")
    require(not extra, f"{where} has unsupported fields {', '.join(sorted(extra))}")


def as_day(value):
    try:
        result = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f"Expected a real YYYY-MM-DD date, got {value!r}") from None
    require(result.isoformat() == value, f"Expected YYYY-MM-DD, got {value!r}")
    return result


def objects(values, where):
    require(
        isinstance(values, list) and all(isinstance(x, dict) for x in values),
        f"{where} must be a list of objects",
    )
    return values


def by_id(rows, where):
    index = {}
    for row in objects(rows, where):
        key = row.get("id")
        label(key)
        require(key not in index, f"Duplicate {where} ID {key!r}")
        index[key] = row
    return index


def positive(value):
    units(value, 1)
    return value
