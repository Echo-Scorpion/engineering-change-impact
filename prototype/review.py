"""Compare two job plans against the same supply. Local, whole-unit examples only."""

import argparse
import json
from collections import Counter, defaultdict, deque
from datetime import date
from pathlib import Path

MAX_DEPTH = 32
MAX_LEAVES = 20_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def fields(value, names):
    require(
        isinstance(value, dict) and set(value) == set(names.split()),
        f"Expected exactly these fields: {names}",
    )


def label(value):
    require(
        isinstance(value, str) and value and value == value.strip() and value.isprintable(),
        f"Invalid label: {value!r}",
    )


def units(value, minimum=0):
    require(type(value) is int and value >= minimum, f"Invalid unit count: {value!r}")


def day(value):
    require(
        isinstance(value, str) and date.fromisoformat(value).isoformat() == value,
        f"Expected YYYY-MM-DD: {value!r}",
    )


def validate(data):
    """Check the small interchange format, including unused revisions."""
    fields(data, "stock assemblies jobs receipts")
    stock, assemblies = data["stock"], data["assemblies"]
    require(isinstance(stock, dict) and isinstance(assemblies, dict), "Expected two catalogs")
    require(stock.keys().isdisjoint(assemblies), "Part and assembly IDs overlap")
    for part, item in stock.items():
        label(part)
        fields(item, "on_hand held")
        units(item["on_hand"])
        units(item["held"])
        require(item["held"] <= item["on_hand"], f"Holds exceed stock for {part}")
    for name, edges in assemblies.items():
        label(name)
        require(isinstance(edges, dict) and edges, f"Empty or invalid assembly: {name}")
        for slot, edge in edges.items():
            label(slot)
            require(isinstance(edge, list) and len(edge) == 2, "Expected [child, quantity]")
            child, qty = edge
            label(child)
            require(child in stock or child in assemblies, f"Unknown component: {child}")
            units(qty, 1)

    # Count every occurrence while caching component definitions. A small,
    # highly shared graph can represent more paths than a reviewer can inspect.
    sizes = {}

    def visit(name, parents):
        if name in stock:
            return 1, 0
        if name in sizes:
            return sizes[name]
        require(name not in parents, f"Cycle at {name}")
        require(len(parents) < MAX_DEPTH, "Assembly hierarchy exceeds the demo depth limit")
        leaves, depth = 0, 0
        for child, _ in assemblies[name].values():
            count, levels = visit(child, parents | {name})
            leaves += count
            depth = max(depth, levels + 1)
        require(depth <= MAX_DEPTH, "Assembly hierarchy exceeds the demo depth limit")
        require(leaves <= MAX_LEAVES, "Too many component paths for this demo")
        sizes[name] = leaves, depth
        return sizes[name]

    for name in assemblies:
        visit(name, set())
    for table, keys in [
        ("jobs", "id need qty before after"),
        ("receipts", "id part qty usable"),
    ]:
        seen = set()
        require(isinstance(data[table], list), f"Expected a list of {table}")
        for row in data[table]:
            fields(row, keys)
            label(row["id"])
            require(row["id"] not in seen, f"Duplicate ID in {table}: {row['id']}")
            seen.add(row["id"])
            units(row["qty"], 1)
            if table == "jobs":
                day(row["need"])
                for side in ("before", "after"):
                    label(row[side])
                    require(row[side] in assemblies, f"Unknown revision: {row[side]}")
            else:
                day(row["usable"])
                label(row["part"])
                require(row["part"] in stock, f"Unknown stock item: {row['part']}")
    require(data["jobs"], "Provide at least one job")
    for side in ("before", "after"):
        leaves = sum(sizes[job[side]][0] for job in data["jobs"])
        require(leaves <= MAX_LEAVES, "Too many component paths for this demo")


def explode(assemblies, part, qty, path=()):
    """Keep both occurrences when the same assembly sits in two slots."""
    if part not in assemblies:
        yield path, {"part": part, "qty": qty}
        return
    for slot, (child, count) in sorted(assemblies[part].items()):
        yield from explode(assemblies, child, qty * count, path + (slot,))


def allocate(data, jobs, paths):
    """One fresh supply pool per plan. Earlier jobs claim even late supply first."""
    pools = defaultdict(deque)
    for part, item in data["stock"].items():
        pools[part].append([None, None, item["on_hand"] - item["held"]])
    for r in sorted(data["receipts"], key=lambda r: (r["usable"], r["id"])):
        pools[r["part"]].append([r["id"], r["usable"], r["qty"]])

    plan = []
    for job, leaves in zip(jobs, paths, strict=True):
        demand = Counter()
        for row in leaves.values():
            demand[row["part"]] += row["qty"]
        for part, need in sorted(demand.items()):
            missing = need
            late = 0
            uses = []
            supply = pools[part]
            while missing and supply:
                ref, usable, left = supply[0]
                take = min(left, missing)
                if take == left:
                    supply.popleft()
                else:
                    supply[0][2] -= take
                if not take:
                    continue
                missing -= take
                delayed = usable is not None and usable > job["need"]
                if delayed:
                    late += take
                uses.append({"receipt": ref, "usable": usable, "qty": take, "late": delayed})
            plan.append(
                {
                    "job": job["id"],
                    "need": job["need"],
                    "part": part,
                    "required": need,
                    "on_time": need - late - missing,
                    "late": late,
                    "unsourced": missing,
                    "allocations": uses,
                }
            )
    return plan


def changes_in_coverage(jobs, original, proposed):
    """Compare shortages by job and part. Keep pre-existing risks separate."""
    pinned = {job["id"]: job["before"] == job["after"] for job in jobs}
    old = {(row["job"], row["part"]): row for row in original}
    new = {(row["job"], row["part"]): row for row in proposed}
    risks = []
    for job, part in sorted(old.keys() | new.keys()):
        prior = old.get((job, part), {})
        current = new.get((job, part), {})
        before = prior.get("late", 0) + prior.get("unsourced", 0)
        after = current.get("late", 0) + current.get("unsourced", 0)
        if before or after:
            risks.append(
                {
                    "job": job,
                    "part": part,
                    "same_revision": pinned[job],
                    "short_before": before,
                    "short_after": after,
                    "unsourced_before": prior.get("unsourced", 0),
                    "unsourced_after": current.get("unsourced", 0),
                }
            )
    return risks


def review(data):
    validate(data)
    jobs = sorted(data["jobs"], key=lambda j: (j["need"], j["id"]))
    paths = {}
    for side in ("before", "after"):
        paths[side] = [dict(explode(data["assemblies"], job[side], job["qty"])) for job in jobs]
    changes = []
    for job, old, new in zip(jobs, paths["before"], paths["after"], strict=True):
        for path in sorted(old.keys() | new.keys()):
            if old.get(path) != new.get(path):
                changes.append(
                    {
                        "job": job["id"],
                        "slots": list(path),
                        "before": old.get(path),
                        "after": new.get(path),
                    }
                )
    before = allocate(data, jobs, paths["before"])
    after = allocate(data, jobs, paths["after"])
    return {
        "changes": changes,
        "risks": changes_in_coverage(jobs, before, after),
        "before": before,
        "after": after,
    }


def describe(item):
    return f"{item['qty']} {item['part']}" if item else "(absent)"


def print_report(result):
    print("Material shortfall on the need date | before -> after")
    if not result["risks"]:
        print("  All listed demand is covered on time in both plans.")
    for risk in result["risks"]:
        status = "same revision" if risk["same_revision"] else "changed revision"
        print(
            f"  Job {risk['job']} ({status}) | {risk['part']} | "
            f"{risk['short_before']} -> {risk['short_after']} short | "
            f"{risk['unsourced_before']} -> {risk['unsourced_after']} unsourced"
        )
    print()
    print("Changed component paths (job quantities)")
    for change in result["changes"]:
        path = " / ".join(change["slots"])
        print(
            f"  Job {change['job']} | {path} | "
            f"{describe(change['before'])} -> {describe(change['after'])}"
        )
    if not result["changes"]:
        print("  No changes to component identity or quantity by slot.")
    for side in ("before", "after"):
        print(f"\n{side.capitalize()} | earliest need first")
        for line in result[side]:
            print(
                f"  {line['need']} | Job {line['job']} | {line['part']} | "
                f"{line['on_time']}/{line['required']} on time | "
                f"{line['late']} late | {line['unsourced']} unsourced"
            )
            for use in line["allocations"]:
                if use["late"]:
                    print(
                        f"    Review expediting {use['qty']} from {use['receipt']} "
                        f"(usable {use['usable']}) to {line['need']}."
                    )
            if line["unsourced"]:
                print(f"    Review sourcing {line['unsourced']} by {line['need']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "plan", type=Path, nargs="?", default=Path(__file__).with_name("carts.json")
    )
    parser.add_argument("--json", action="store_true", help="Include every supply allocation")
    args = parser.parse_args()
    try:
        data = json.loads(
            args.plan.read_text(encoding="utf-8"), object_pairs_hook=unique_fields
        )
        result = review(data)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_report(result)


if __name__ == "__main__":
    main()
