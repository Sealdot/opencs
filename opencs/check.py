"""Check billing evidence locally, without accounts, model calls or a server."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from opencs import baseline
from opencs.examples.billing import CASES, resource, run_billing
from opencs.examples.billing_checks import Row
from opencs.examples.billing_events import inspect_events
from opencs.examples.billing_import import InvalidCase
from opencs.examples.billing_review import inspect_billing


def _first(review: Row) -> str:
    issue = review["issues"][0]
    refs = ", ".join(issue["evidence_refs"])
    where = f" ({refs})" if refs else ""
    return f"{issue['code']}{where}  {issue['next_action']}"


def render(review: Row) -> str:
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
    if life := review.get("lifecycle"):
        rows.extend(
            [
                f"Observed state     {life['state']}",
                f"Attempt / version  {life['attempt']} / {life['version']}",
                f"First human reply  {review['first_reply']}",
            ]
        )
    if sim := review.get("simulation"):
        rows.extend(
            [
                "Simulated states   " + " -> ".join(sim["states"]),
                f"Attempt / version  {sim['attempt']} / {sim['version']}",
                f"Simulated pickup   {sim['acceptance']}",
                f"First human reply  {sim['first_reply']}",
                f"Rejected callbacks {sim['rejected_callbacks']}",
                "Follow-up          AI paused",
            ]
        )
    if review["scenario_passed"] is None:
        rows.append("D6 scenario        not_evaluated (event import)")
    if review["issues"]:
        rows.append("First issue        " + _first(review))
        if len(review["reasons"]) > 1:
            rows.append("Also check         " + ", ".join(review["reasons"][1:]))
    return "\n".join(rows)


def _unique(pairs: list[tuple[str, Any]]) -> Row:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InvalidCase("Duplicate JSON key")
    return result


def _load(path: Path) -> tuple[str, Row]:
    doc = None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        reader = inspect_events if "format" in doc or "events" in doc else inspect_billing
        report = reader(doc, resource("policy.json"), resource("scenario.json"))
        key = doc.get("case_id") if reader is inspect_events else None
        return key or baseline.file_key(path.name), report
    except InvalidCase as error:
        key = doc.get("case_id") if isinstance(doc, dict) else None
        if isinstance(key, str) and key.startswith("CS-") and baseline.ID.fullmatch(key):
            error.case_id = key
        raise
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        RecursionError,
        OverflowError,
    ):
        raise InvalidCase("Expected a readable billing trace or opencs.billing.v1 case") from None


def _batch(paths: list[Path]) -> tuple[int, Row]:
    cases = []
    counts = {"passed": 0, "failed": 0, "invalid": 0}
    for index, path in enumerate(paths, 1):
        try:
            key, review = _load(path)
        except InvalidCase as error:
            counts["invalid"] += 1
            cases.append(
                {
                    "index": index,
                    "case_id": error.case_id or baseline.file_key(path.name),
                    "status": "invalid",
                    "error": str(error),
                }
            )
            print(f"[{index}] INVALID  {error}")
            continue
        status = "passed" if review["offline_passed"] else "failed"
        counts[status] += 1
        cases.append({"index": index, "case_id": key, "status": status, "review": review})
        label = "PASS" if review["offline_passed"] else "CHECK  " + _first(review)
        print(f"[{index}] {label}")
    code = 2 if counts["invalid"] else int(counts["failed"] > 0)
    print(
        f"{len(paths)} cases   {counts['passed']} passed   {counts['failed']} failed   "
        f"{counts['invalid']} invalid"
    )
    return code, {"offline_passed": code == 0, "total": len(paths), **counts, "cases": cases}


def _save_examples(directory: Path) -> None:
    paths = [directory / name for name in ("billing-template.json", "billing-mapped.json")]
    directory.mkdir(parents=True, exist_ok=True)
    if any(path.exists() or path.is_symlink() for path in paths):
        raise InvalidCase("Example files already exist")
    for path in paths:
        with path.open("x", encoding="utf-8") as f:
            json.dump(resource(path.name), f, indent=2)
            f.write("\n")
    print("Wrote billing-template.json and billing-mapped.json")


def _paths(files: list[Path], output: Path | None) -> list[Path]:
    paths = []
    for path in files:
        if path.is_dir():
            if output and output.resolve().parent == path.resolve():
                raise InvalidCase("Keep the output file outside the input directory")
            children = sorted(path.glob("*.json"))
            if not children:
                raise InvalidCase("No JSON files in batch directory")
            paths.extend(children)
        else:
            paths.append(path)
    if output and any(
        path.resolve() == output.resolve()
        or (path.exists() and output.exists() and path.samefile(output))
        for path in paths
    ):
        raise InvalidCase("Choose a different output path to preserve the input")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--case", choices=CASES, default="two-turns")
    source.add_argument("--input", type=Path, help="Read one runtime trace or de-identified case")
    source.add_argument(
        "--batch",
        type=Path,
        nargs="+",
        metavar="PATH",
        help="Check ordered JSON files or directories",
    )
    source.add_argument(
        "--write-examples", type=Path, metavar="DIR", help="Copy two synthetic event exports"
    )
    parser.add_argument("--output", type=Path, help="Save the compact review as JSON")
    parser.add_argument("--baseline", type=Path, help="Compare a batch with a reviewed baseline")
    parser.add_argument(
        "--save-baseline", type=Path, help="Write observations to a new baseline file"
    )
    parser.add_argument(
        "--accept-current",
        action="store_true",
        help="Set reviewed current results as expectations when saving",
    )
    args = parser.parse_args()
    if (args.baseline or args.save_baseline or args.accept_current) and not args.batch:
        parser.error("Baseline options require --batch")
    if args.accept_current and not args.save_baseline:
        parser.error("--accept-current requires --save-baseline")
    try:
        if args.write_examples:
            if args.output:
                parser.error("--write-examples takes a directory only")
            _save_examples(args.write_examples)
            return 0
        if args.batch:
            paths = _paths(args.batch, args.output)
            previous = None
            if args.baseline:
                _paths([args.baseline], args.output)
                if args.baseline.resolve() in {p.resolve() for p in paths}:
                    raise InvalidCase("Keep the baseline outside the input directory")
                try:
                    previous = json.loads(
                        args.baseline.read_text("utf-8"), object_pairs_hook=_unique
                    )
                    baseline.validate(previous)
                except (ValueError, RecursionError):
                    raise InvalidCase("Expected a valid opencs.baseline.v1 file") from None
            if args.save_baseline:
                _paths(args.batch, args.save_baseline)
                if args.output and args.output.resolve() == args.save_baseline.resolve():
                    raise InvalidCase("Choose separate baseline and report files")
            code, review = _batch(paths)
            comparison = baseline.compare(review["cases"], previous)
            review["comparison"] = comparison
            if previous is not None:
                for entry in comparison["cases"]:
                    print(f"{entry['case_id']}  {entry['status']}")
                print(f"Matched {comparison['matched']} of {comparison['total']} expectations")
                code = 0 if comparison["passed"] else 1
            if "invalid" in comparison["counts"]:
                code = 2
                review["offline_passed"] = False
                if not review["invalid"]:
                    print("Duplicate case IDs. Use unique CS-001 style identifiers.")
            elif args.save_baseline:
                saved = baseline.snapshot(comparison, accept_current=args.accept_current)
                args.save_baseline.parent.mkdir(parents=True, exist_ok=True)
                with args.save_baseline.open("x", encoding="utf-8") as out:
                    json.dump(saved, out, indent=2)
                    out.write("\n")
        else:
            if args.input:
                if args.input.is_dir():
                    parser.error("Use --batch for a directory")
                _paths([args.input], args.output)
                _, review = _load(args.input)
            else:
                review = run_billing(case=args.case)["review"]
            print(render(review))
            code = int(not review["offline_passed"])
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
        return code
    except InvalidCase as error:
        parser.error(str(error))
    except (OSError, RuntimeError):
        parser.error("Cannot access input or write the report")


if __name__ == "__main__":
    raise SystemExit(main())
