"""Public v1 projection. Preserve the original engine's array order."""


def project(result: dict) -> dict:
    """Keep every comparison risk, but only late proposed allocations."""
    return {
        "status": "ok",
        "changes": result["changes"],
        "risks": result["risks"],
        "late_lines": [
            {
                "job": row["job"],
                "part": row["part"],
                "receipt": use["receipt"],
                "qty": use["qty"],
                "need": row["need"],
                "usable": use["usable"],
            }
            for row in result["after"]
            for use in row["allocations"]
            if use["late"]
        ],
    }
