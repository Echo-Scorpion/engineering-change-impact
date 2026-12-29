"""Adapter for an independent fictional equipment manufacturer's nested export."""

from prototype.review import label, require

from .validation import fields, objects

SCHEMA = "equipment.export/1"


def equipment_plan(export):
    fields(
        export,
        "schema recipes inventory work supply",
        "context",
        where="equipment export",
    )
    stock, assemblies, jobs, receipts = {}, {}, [], []
    for row in objects(export["inventory"], "inventory"):
        fields(row, "item count blocked", where="inventory item")
        item = row["item"]
        label(item)
        require(
            item not in stock,
            f"Which balance applies to {item}? Supply one inventory row.",
        )
        stock[item] = {"on_hand": row["count"], "held": row["blocked"]}
    for recipe in objects(export["recipes"], "recipes"):
        fields(recipe, "revision components", where="recipe")
        revision = recipe["revision"]
        label(revision)
        require(revision not in assemblies, f"Multiple recipes for {revision}")
        slots = assemblies[revision] = {}
        for i, row in enumerate(objects(recipe["components"], "components"), 1):
            where = f"{revision} component {i}"
            position = row.get("position")
            require(
                isinstance(position, str)
                and position.strip()
                and position not in slots,
                f"{where}. Which stable position identifies this component? "
                "Correct the source or supply a reviewed occurrence mapping.",
            )
            fields(row, "position component per_parent", where=where)
            slots[position] = [row["component"], row["per_parent"]]
    for row in objects(export["work"], "work"):
        fields(row, "number count kit_day from to", where="work order")
        jobs.append(
            {
                "id": row["number"],
                "need": row["kit_day"],
                "qty": row["count"],
                "before": row["from"],
                "after": row["to"],
            }
        )
    for row in objects(export["supply"], "supply"):
        fields(row, "reference item balance available", where="open supply")
        receipts.append(
            {
                "id": row["reference"],
                "part": row["item"],
                "qty": row["balance"],
                "usable": row["available"],
            }
        )
    return {
        "stock": stock,
        "assemblies": assemblies,
        "jobs": jobs,
        "receipts": receipts,
    }
