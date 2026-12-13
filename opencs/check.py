"""Inspect a synthetic billing handoff without accounts, model calls or a server."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from opencs.examples.billing import CASES, resource, run_billing
from opencs.examples.billing_review import inspect_billing


def render(review: dict[str, Any]) -> str:
    status = "PASS" if review["offline_passed"] else "CHECK"
    rows = [
        f"OpenCS   /   Offline billing review   /   {status}",
        f"Request            {review['request']}",
        f"Facts in note      {review['facts_in_note']} of {review['facts_required']}",
    ]
    labels = {
        "context": "Private note",
        "assignment": "Team assignment",
        "open": "Open conversation",
    }
    rows.extend(f"{labels[key]:19}{value}" for key, value in review["steps"].items())
    rows.extend(
        [
            f"Human acceptance   {review['human_acceptance']}",
            f"Resolution         {review['resolution'] or 'not_recorded'}",
        ]
    )
    if review["reasons"]:
        rows.append("Review             " + ", ".join(review["reasons"]))
    return "\n".join(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--case", choices=CASES, default="two-turns")
    source.add_argument("--input", type=Path, help="Recheck a trusted OpenCS billing JSON trace")
    parser.add_argument("--output", type=Path, help="Save only the compact review as JSON")
    args = parser.parse_args()
    if args.input is not None:
        if args.output and args.input.resolve() == args.output.resolve():
            parser.error("Choose a different output path to preserve the trace")
        try:
            trace = json.loads(args.input.read_text(encoding="utf-8"))
            review = inspect_billing(trace, resource("policy.json"), resource("scenario.json"))
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            RecursionError,
        ):
            parser.error("Expected a single, intact OpenCS billing trace")
    else:
        review = run_billing(case=args.case)["review"]
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
    print(render(review))
    return 0 if review["offline_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
