"""Proof from a fresh bundle, with no site packages and no local project on the import path."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

if __package__:
    from .package import APP, BUNDLE, artifacts
else:
    from package import APP, BUNDLE, artifacts


def check(condition, why):
    if not condition:
        raise RuntimeError(why)


def check_handoff(sample, call, save):
    """Check the business outcome at the executable boundary without importing the engine."""
    erp = sample / "erp"
    for case, job, short in (
        ("serial-split", "42", 1),
        ("protected", "41", 2),
        ("inspection", "42", 2),
        ("cleared", "42", 1),
    ):
        result = call(erp / f"{case}.json", "--explain")
        (risk,) = result["findings"]
        check(
            (risk["job"], risk["late"], risk["unsourced"]) == (job, short, 0)
            and not any(a["kind"] == "source" for a in result["actions"]),
            f"Wrong allocation or duplicate purchase on {case}",
        )
    delta = call(erp / "cleared.json", "--compare", erp / "inspection.json")
    check(
        delta["schema"] == "change-impact.comparison/2"
        and delta["coverage"]["differences"][-1]["gain"] == 1
        and {"context.calendar", "context.orders"} <= set(delta["changed"])
        and "actions" not in delta,
        "Clearance did not supersede the prior inspection evidence",
    )
    source = erp / "work-center.json"
    request = call(source, "--planning")
    move = {
        "type": "move",
        "line": "PO-72/1",
        "qty": 2,
        "usable": "2027-01-13",
        "premium_minor": 1000,
    }
    proposal = {
        "schema": "change-impact.scenario/1",
        "basis": request["basis"],
        "actions": [move],
    }
    first = call(source, "--scenario", save("material only.json", proposal))
    check(
        first["effect"]["net_avoided_minor"] == -1000
        and first["evidence"]["production"][0]["first_slot"] == "2027-01-15",
        "Expedite alone incorrectly resolved the staffing constraint",
    )
    proposal["actions"].extend(
        [
            {"type": "route", "route": "Cover-1"},
            {
                "type": "slots",
                "provider": "Offline planner",
                "days": {"42": "2027-01-13"},
            },
        ]
    )
    path = save("staff and material.json", proposal)
    recovered = call(source, "--scenario", path)
    check(
        recovered["effect"]["net_avoided_minor"] == 8500
        and recovered["effect"]["production_restored"] == ["42"]
        and not recovered["effect"]["losses"],
        "Could not verify an independent schedule with staff and material",
    )
    changed = json.loads(source.read_bytes())
    changed["context"]["configuration"] = "Cart / revised"
    call(save("changed configuration.json", changed), "--scenario", path, ok=False)


def prove():
    release = artifacts()
    with TemporaryDirectory(prefix="Review clean ") as folder:
        unpacked = Path(folder) / "Fresh source"
        isolated = Path(folder) / "Empty studio"
        isolated.mkdir()
        with ZipFile(io.BytesIO(release[BUNDLE])) as archive:
            archive.extractall(unpacked)
        check(
            release == artifacts(unpacked), "Distribution did not rebuild byte for byte"
        )
        env = {**os.environ, "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        for key in ("PYTHONPATH", "PYTHONHOME"):
            env.pop(key, None)
        app = unpacked / APP
        command = [sys.executable, "-I", "-S", str(app)]

        def call(*args, ok=True, html=False):
            process = subprocess.run(
                [*command, *args],
                cwd=isolated,
                env=env,
                capture_output=True,
                timeout=90,
            )
            if not ok:
                check(
                    process.returncode
                    and not process.stdout
                    and b"Traceback" not in process.stderr,
                    "Invalid evidence returned advice or failed ungracefully",
                )
                return
            check(process.returncode == 0, process.stderr.decode("utf-8", "replace"))
            return process.stdout if html else json.loads(process.stdout)

        def save(name, data):
            path = isolated / name
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return path

        subprocess.run(
            [sys.executable, "-I", "-S", unpacked / "verify.py", "--run", *command],
            cwd=isolated,
            env=env,
            check=True,
            timeout=240,
        )
        sample = unpacked / "samples"
        pump = sample / "pump.json"
        before = pump.read_bytes()
        mapped = call(pump, "--explain")
        check(mapped["findings"][0]["job"] == "72", "Missing unchanged service job")
        bad = json.loads(before)
        del bad["recipes"][0]["components"][1]["position"]
        call(save("ambiguous.json", bad), "--explain", ok=False)
        check(
            call(pump, "--explain") == mapped, "Bad source contaminated the next review"
        )
        plans = sample / "three-jobs"
        start = call(plans, "--explain")
        actions = [{"type": "move", "line": "L2", "qty": 2, "usable": "2027-01-14"}]
        doc = {
            "schema": "change-impact.scenario/1",
            "basis": start["basis"],
            "actions": actions,
        }
        ineffective = call(plans, "--scenario", save("failed move.json", doc))
        check(
            ineffective["effect"]["remaining_jobs"] == ["42", "43"],
            "Ineffective remedy hidden",
        )
        check(
            ineffective["after"][1]["allocations"][-1]["receipt"] == "L2",
            "Missing earlier competing allocation",
        )
        actions.append({"type": "move", "line": "L1", "qty": 2, "usable": "2027-01-13"})
        follow_up = ineffective["actions"][0]
        check(
            follow_up.get("proposal") == actions[-1]
            and follow_up["effect"]["restored_jobs"] == ["42", "43"],
            "Lost the earlier job's remedy after the open lines swapped allocations",
        )
        joint = call(plans, "--scenario", save("two receipts.json", doc))
        check(
            joint["effect"]["restored_jobs"] == ["42", "43"]
            and not joint["effect"]["losses"],
            "Joint remedy did not restore both jobs safely",
        )
        review = save("saved review.json", joint)
        snapshot = save("portable snapshot.json", call(plans, "--snapshot"))
        check(
            call(snapshot, "--check", review) == joint, "Review did not replay exactly"
        )
        sheet = call(snapshot, "--check", review, "--report", "--job", "42", html=True)
        check(
            joint["scenario_id"].encode() in sheet,
            "Case sheet lost the selected preview",
        )
        call(pump, "--check", review, ok=False)
        old = save(
            "previous policy.json", {**joint, "schema": "change-impact.review/1"}
        )
        call(snapshot, "--check", old, ok=False)
        check_handoff(sample, call, save)
        check(call(plans, "--explain") == start, "Preview altered the original export")
        check(before == pump.read_bytes(), "Import edited its source")
        check(release == artifacts(unpacked), "Read-only proof altered packaged files")
        print(
            "PASS  Isolated application, all seven CSV cases, independent import, missing position,"
            " split demand, ineffective and joint moves, recovery, print, old policy and stale refusal,"
            " serials, reservations, clearance, staffing, planning handoff and rebuild."
        )


if __name__ == "__main__":
    prove()
