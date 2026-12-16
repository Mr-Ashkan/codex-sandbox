"""Check one run or a batch of runs against a policy."""

import argparse
import json
import sys
from pathlib import Path

from .core import evaluate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path, help="Policy JSON file")
    parser.add_argument("traces", help="Run JSON, an array of runs, or - for stdin")
    parser.add_argument(
        "--json", action="store_true", help="Print a machine-readable report"
    )
    args = parser.parse_args(argv)
    try:
        policy = json.loads(args.policy.read_text(encoding="utf-8-sig"))
        raw = (
            sys.stdin.buffer.read()
            if args.traces == "-"
            else Path(args.traces).read_bytes()
        )
        traces = json.loads(raw)
        if not isinstance(traces, list):
            traces = [traces]
        if not traces:
            raise ValueError("the trace list is empty")
        reports = [evaluate(trace, policy) for trace in traces]
    except (OSError, TypeError, ValueError, RecursionError) as error:
        print(f"tracecheck: {error}", file=sys.stderr)
        return 2

    count = sum(report["passed"] for report in reports)
    if args.json:
        print(
            json.dumps(
                {"passed": count, "total": len(reports), "runs": reports}, indent=2
            )
        )
    else:
        for report in reports:
            verdict = "PASS" if report["passed"] else "FAIL"
            print(f"{verdict}  {report['id']}")
            for failure in report["failures"]:
                print(f"      {failure}")
        print(f"{count}/{len(reports)} passed")
    return 0 if count == len(reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
