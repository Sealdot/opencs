"""Build a portable, local-only handoff viewer from the installed synthetic fixtures."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from copy import deepcopy
from importlib.resources import files
from pathlib import Path

from opencs import __version__
from opencs.domain.handoff import TRANSITIONS
from opencs.examples import billing_checks, billing_import
from opencs.examples.billing import resource, run_billing
from opencs.examples.billing_checks import Row
from opencs.examples.billing_human import SIMULATIONS
from opencs.examples.billing_lifecycle import CALLBACKS


def service_example(*, retry: bool = False, stale: bool = False) -> Row:
    """Synthetic v1 observations with opaque action bindings, no provider payloads."""
    case = resource("billing-template.json")
    case["case_id"] = "CS-103" if stale else "CS-102" if retry else "CS-101"
    path = ["handoff_accepted", "handoff_in_progress"]
    if retry:
        path = ["handoff_failed", "handoff_retried", *path]
    if stale:
        path = ["handoff_failed", "handoff_retried", "handoff_accepted"]
    for i, kind in enumerate(path, 1):
        case["events"].append(
            {
                **case["scope"],
                "kind": kind,
                "event_id": f"cb-{i}",
                "ref": f"observed-{i}",
                "handoff_id": "h",
                "source": CALLBACKS[kind][1],
                "attempt": 2 if (retry or stale) and i > 1 and not (stale and i == 3) else 1,
                "expected_version": i,
                "version": i + 1,
                "occurred_at": f"2026-09-07T08:0{i + 1}:00Z",
            }
        )
    return case


def examples() -> dict[str, Row]:
    mapped = resource("billing-mapped.json")
    template = resource("billing-template.json")
    wrong_team = deepcopy(mapped)
    wrong_team["events"][-2]["desk"] = 9
    failed = deepcopy(template)
    del failed["events"][-2:]
    failed["events"][-1].update(delivery="failed", status=503)
    uncertain = deepcopy(template)
    uncertain["events"].pop()
    uncertain["events"][-1]["delivery"] = "unknown"
    del uncertain["events"][-1]["status"]
    missing = deepcopy(template)
    del missing["events"][-3]["facts"]["get_invoice"]
    missing["replay_unchanged"] = False
    return {
        "wrong-team": wrong_team,
        "two-turns": template,
        "mapped": mapped,
        "note-503": failed,
        "team-timeout": uncertain,
        "missing-facts": missing,
        "first-service": service_example(),
        "retry-success": service_example(retry=True),
        "stale-callback": service_example(stale=True),
    }


def exercises() -> dict[str, list[Row]]:
    """Project only synthetic lifecycle evidence, separate from all imported records."""
    result = {}
    for name in SIMULATIONS:
        run = run_billing(case=name)
        review = run["review"]
        if not review["offline_passed"] or not review["simulation"]["ai_paused"]:
            raise ValueError("The synthetic handoff exercise failed")
        steps: list[Row] = [
            {"kind": r["kind"], "ref": r["ref"]}
            for r in run["audit"]
            if r["kind"] in {"handoff_requested", "handoff_delivery_result"}
        ]
        simulation = run["simulation"]
        audit = simulation["audit"]
        for callback, row in zip(simulation["callbacks"], audit[1:-2:2], strict=True):
            steps.append(
                {
                    "kind": row["kind"],
                    "ref": row["ref"],
                    "trigger": callback["trigger"],
                    "attempt": callback["proposal"]["attempt"],
                }
            )
        steps.append({"kind": audit[-1]["kind"], "ref": audit[-1]["ref"]})
        result[name] = steps
    return result


def rules() -> Row:
    """Share the import vocabulary, allowlists and remediation text with the CLI."""
    policy = resource("policy.json")
    return {
        "format": billing_import.FORMAT,
        "callbacks": CALLBACKS,
        "edges": sorted(TRANSITIONS),
        "base": sorted(billing_import._BASE),
        "columns": {k: sorted(v) for k, v in billing_import._COLUMNS.items()},
        "required": sorted(billing_import.MINIMUM),
        "fields": sorted(billing_import.FIELDS),
        "tools": policy["allowed_tools"],
        "reason": policy["handoff_reason"],
        "resolution": policy["expected_resolution"],
        "intent": resource("scenario.json")["expect"]["intent"],
        "advice": billing_checks._ADVICE,
    }


def _hash(content: str) -> str:
    return base64.b64encode(hashlib.sha256(content.encode()).digest()).decode("ascii")


def render() -> str:
    """No user paths or imported data are included in this artifact."""
    root = files("opencs").joinpath("replay_web")

    def asset(name: str) -> str:
        return root.joinpath(name).read_text(encoding="utf-8")

    config = json.dumps(
        {
            "version": __version__,
            "rules": rules(),
            "examples": examples(),
            "exercises": exercises(),
        },
        separators=(",", ":"),
    )
    script = "\n".join(
        [
            '"use strict";',
            "const config = " + config.replace("<", r"\u003c") + ";",
            asset("events.js"),
            asset("labels.js"),
            asset("compare.js"),
            asset("app.js"),
            asset("batch.js"),
            asset("mapping.js"),
        ]
    )
    style = asset("style.css")
    return (
        asset("index.html")
        .replace("@version@", __version__)
        .replace("@css_hash@", _hash(style))
        .replace("@js_hash@", _hash(script))
        .replace("@style@", style)
        .replace("@script@", script)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("OpenCS-Replay.html"))
    path = parser.parse_args().output
    if path.suffix.lower() != ".html":
        parser.error("Choose a new .html file")
    content = render()
    try:
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(content)
    except OSError:
        parser.error("Cannot write the page. Use a new filename in a writable directory.")
    print("Offline replay page created. Open the HTML file locally in a browser.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
