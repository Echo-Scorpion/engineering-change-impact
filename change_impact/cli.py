"""Command-line boundary for the stable interchange format."""

import argparse
import json
import sys
from pathlib import Path

from prototype.review import review

from .analysis import analyze
from .csv_input import InvalidPacket, checked_packet
from .decision import project
from .exchange import REVIEW, SCENARIO, restore, planning_request
from .history import compare
from .snapshot import capture, decode, load_snapshot


def _review(args):
    snapshot = load_snapshot(args.source)
    if args.compare:
        earlier = load_snapshot(args.compare)
        result = compare(earlier, snapshot)
        load_snapshot(args.compare).check(earlier.basis)
    elif args.scenario or args.check:
        path, schema = (
            (args.scenario, SCENARIO) if args.scenario else (args.check, REVIEW)
        )
        captured = capture(path)
        saved = decode(captured.get("input.json", b""))
        if (
            args.check
            and isinstance(saved, dict)
            and saved.get("schema") == "change-impact.review/1"
        ):
            raise ValueError(
                "Earlier review policy. Reopen the source and calculate a new review."
            )
        if not isinstance(saved, dict) or saved.get("schema") != schema:
            raise ValueError(f"Expected {schema}")
        result = restore(snapshot, saved)
    else:
        result = analyze(snapshot)
    if args.planning:
        result = planning_request(snapshot, snapshot.basis, result["scenario"])
    elif args.report:
        from .report import render

        result = render(result, args.job, args.part)
    # If a long review raced an export, suppress the result.
    if (args.scenario or args.check) and capture(path) != captured:
        raise ValueError(
            "The saved scenario or review changed during calculation. Reopen it."
        )
    load_snapshot(args.source).check(snapshot.basis)
    return snapshot.document if args.snapshot else result


def main(argv=None, *, engine=review):
    parser = argparse.ArgumentParser(
        description="Read-only engineering change analysis. "
        "A four-file CSV directory alone returns the original comparison format."
    )
    parser.add_argument(
        "source", type=Path, help="four-CSV folder or JSON source with a review option"
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--snapshot", action="store_true", help="export a portable checked snapshot"
    )
    actions.add_argument(
        "--explain", action="store_true", help="show decisions and their sources"
    )
    actions.add_argument(
        "--scenario", type=Path, help="replay a scenario JSON against its inputs"
    )
    actions.add_argument(
        "--check", type=Path, help="reproduce and verify a saved review JSON"
    )
    actions.add_argument(
        "--compare", type=Path, metavar="EARLIER", help="compare to an earlier snapshot"
    )
    actions.add_argument(
        "--serve", action="store_true", help="open a local, read-only review service"
    )
    parser.add_argument(
        "--open", action="store_true", help="launch the browser with --serve"
    )
    parser.add_argument(
        "--port", type=int, help="loopback port with --serve, default automatic"
    )
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument(
        "--report", action="store_true", help="print a static HTML case sheet to stdout"
    )
    formats.add_argument(
        "--planning", action="store_true", help="export a checked planning request"
    )
    parser.add_argument("--job", help="job on the case sheet")
    parser.add_argument("--part", help="component on the case sheet")
    args = parser.parse_args(argv)
    if (args.report or args.planning) and (args.serve or args.snapshot or args.compare):
        parser.error(
            "Use report or planning output with a source, scenario or saved review"
        )
    if (args.job is not None or args.part is not None) and not args.report:
        parser.error("Choose --report to select a job or part")
    if (args.port is not None or args.open) and not args.serve:
        parser.error("--open and --port require --serve")
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("Use a port in the range 0 to 65535")
    rich = (
        args.explain
        or args.snapshot
        or args.check
        or args.scenario
        or args.compare
        or args.report
        or args.planning
    )
    try:
        if args.serve:
            from .server import serve

            return serve(args.source, args.port or 0, args.open)
        if rich:
            output = _review(args)
        else:
            with checked_packet(args.source) as packet:
                output = project(engine(packet.plan))
    except InvalidPacket as exc:
        if rich:
            parser.error(str(exc))
        output = exc.finding
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    text = (
        output
        if args.report
        else json.dumps(output, ensure_ascii=False, allow_nan=False)
    )
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    return 0
