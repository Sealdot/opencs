"""Regression tests for the standalone viewer and its parity with the Python checker."""

import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from opencs import replay
from opencs.examples.billing import resource
from opencs.examples.billing_checks import Row
from opencs.examples.billing_events import inspect_events
from opencs.examples.billing_import import InvalidCase

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "opencs/replay_web"


def test_viewer_is_self_contained_and_pins_its_script_and_style() -> None:
    page = replay.render()
    assert page == replay.render()
    assert "default-src 'none'" in page and "connect-src 'none'" in page
    assert "unsafe-inline" not in page and "unsafe-eval" not in page
    for tag in ("script", "style"):
        [body] = re.findall(f"<{tag}>(.*?)</{tag}>", page, flags=re.DOTALL)
        digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
        assert f"'sha256-{digest}'" in page
    for fragment in (
        " src=",
        "innerHTML",
        "localStorage",
        "sessionStorage",
        "indexedDB",
        "fetch(",
        "XMLHttpRequest",
        "sendBeacon",
        "WebSocket",
        "document.cookie",
        "eval(",
    ):
        assert fragment not in page


def test_cli_never_replaces_a_case_or_existing_viewer(tmp_path: Path) -> None:
    command = [sys.executable, "-m", "opencs.replay", "--output"]
    page = tmp_path / "回放.html"
    subprocess.run([*command, page], cwd=ROOT, check=True)
    assert page.read_text(encoding="utf-8") == replay.render()
    page.write_text("keep")
    for path in (page, tmp_path / "case.json"):
        result = subprocess.run([*command, path], cwd=ROOT, capture_output=True)
        assert result.returncode == 2
    assert page.read_text() == "keep"
    assert not (tmp_path / "case.json").exists()


@pytest.mark.parametrize(
    ("example", "reasons"),
    [
        ("wrong-team", ["team_mismatch"]),
        ("two-turns", []),
        ("mapped", []),
        ("note-503", ["context_failed"]),
        ("team-timeout", ["assignment_unknown"]),
        ("missing-facts", ["facts_missing_or_inconsistent", "replay_changed"]),
    ],
)
def test_synthetic_examples(example: str, reasons: list[str]) -> None:
    report = inspect_events(
        replay.examples()[example], resource("policy.json"), resource("scenario.json")
    )
    assert report["reasons"] == reasons
    assert report["human_acceptance"] == "not_verified"
    assert report["resolution"] == "pending_human"


def test_human_exercises_only_include_synthetic_audit_steps() -> None:
    paths = replay.exercises()
    assert [item["kind"] for item in paths["late-callback"]] == [
        "handoff_requested",
        "handoff_delivery_result",
        "handoff_failed",
        "handoff_requested",
        "handoff_rejected",
        "agent_suppressed",
    ]
    assert paths["first-reply"][-2]["kind"] == "handoff_in_progress"
    assert paths["human-accepted"][-2]["kind"] == "handoff_accepted"
    assert paths["unanswered"][-2]["kind"] == "handoff_rejected"
    for steps in paths.values():
        assert steps[-1]["kind"] == "agent_suppressed"
        assert all(set(item) <= {"kind", "ref", "trigger", "attempt"} for item in steps)


def variations() -> list[Row]:
    examples = replay.examples()
    template = examples["two-turns"]
    cases = list(examples.values())

    def new() -> Row:
        case = deepcopy(template)
        cases.append(case)
        return case

    for i, event in enumerate(template["events"]):
        new()["events"].pop(i)
        for key in event:
            del new()["events"][i][key]
        for key in ("ref", "tenant_id", "conversation_id", "event_id", "kind", "unauthorized"):
            new()["events"][i][key] = "invalid" if key != "ref" else "r2"
        if "delivery" in event:
            for delivery in ("sent", "unknown", "failed"):
                for status in (99, 204, 400, 503):
                    new()["events"][i].update(delivery=delivery, status=status)
            for key in ("action_id", "target"):
                new()["events"][i][key] = "other"
    for n in range(1, len(template["events"])):
        del new()["events"][n:]
    for key in ("stale", "expired"):
        new()["events"][6]["value"][key] = True
    for expiry in ("2026-09-07T10:01:00+02:00", "2026-09-07T08:01:00.000001Z", "invalid"):
        new()["events"][6]["value"]["expires_at"] = expiry
    for stamp in ("2026-09-07T08:00:00", "2026-09-07T08:00:00+01:00", "2026-02-30T08:00:00Z"):
        new()["events"][8]["occurred_at"] = stamp
    for values in ({"name": "issue_refund"}, {"action_id": "unknown"}, {"authorized": False}):
        new()["events"][2].update(values)
    amounts: tuple[object, ...] = (None, True, "500", 500.0, 500, [], {})
    for value in amounts:
        new()["events"][11]["facts"]["get_invoice"]["fields"]["amount"] = value
    denied = new()["events"]
    denied[2]["kind"] = "tool_denied"
    del denied[2]["authorized"], denied[3]
    for kind in ("tool_failed", "tool_unknown"):
        row = new()["events"][6]
        row["kind"] = kind
        del row["value"]
    new()["events"][4]["arguments"]["customer_id"] = "other"
    swapped = new()["events"]
    swapped[4]["arguments"]["invoice_id"] = "a"
    swapped[6]["value"]["invoice_id"] = "b"
    new()["events"][7]["draft_replaced"] = True
    new()["events"][7]["template_id"] = "other"
    new()["events"][11]["private"] = False
    new()["events"][10]["resolution"] = "resolved"
    new()["events"][9]["team_id"] = 8
    new()["events"][12]["action_id"] = "h:context"
    new()["events"][13]["state"] = "closed"
    delayed = new()["events"]
    delayed.append({**delayed.pop(7), "event_id": "m2"})
    new().pop("replay_unchanged")
    assignment = new()
    assignment["expect"]["mode"] = "assignment"
    assignment["events"].pop()
    new()["mapping"] = {"columns": {"a": "ref", "b": "ref"}}
    new()["mapping"] = {"kinds": {"reply": "assignment"}}
    new()["mapping"] = {"columns": None}
    collision = new()
    collision["mapping"] = {"columns": {"alias": "kind"}}
    collision["events"][0]["alias"] = "event_received"
    new()["events"][0]["kind"] = "__proto__"
    new()["events"][1]["name"] = "constructor"
    new()["expect"]["team_id"] = 9.0
    for key, value in (
        ("handoff_id", "mismatch"),
        ("customer_id", "elsewhere"),
        ("expected_version", 7),
        ("source", "assignment"),
        ("attempt", 0),
        ("attempt", True),
        ("version", 1.0),
        ("event_id", "m1"),
        ("occurred_at", "2026-12-01"),
        ("source", ""),
    ):
        callback = replay.service_example()
        callback["events"][-2][key] = value
        cases.append(callback)
    for kind, source in (
        ("handoff_cancelled", "cancellation"),
        ("handoff_failed", "failure"),
        ("handoff_in_progress", "human_reply"),
    ):
        callback = replay.service_example()
        callback["events"].pop()
        callback["events"][-1].update(kind=kind, source=source)
        cases.append(callback)
    for attempt in (1, 2):
        callback = replay.service_example()
        callback["events"].append({**callback["events"][-1], "ref": "replay", "attempt": attempt})
        cases.append(callback)
    for case_id in ("client@example.invalid", "CS-002", "CS-002\n", None, False):
        new()["case_id"] = case_id
    return cases


def browser_reports(sources: list[str]) -> list[Row | None]:
    if not shutil.which("node"):
        pytest.skip("Install Node 22+ for browser engine parity tests")
    # Run the actual viewer logic with no DOM, network, packages or fixture files.
    script = """
    const {rules, sources} = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
    const reader = require("./events.js")(rules);
    const reports = sources.map(source => {
      try { return reader.inspect(reader.parse(source)).report; }
      catch (error) {
        if (!(error instanceof reader.InvalidCase)) throw error;
        return null;
      }
    });
    process.stdout.write(JSON.stringify(reports));
    """
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ASSETS,
        text=True,
        input=json.dumps({"rules": replay.rules(), "sources": sources}),
        capture_output=True,
        check=True,
    )
    reports: list[Row | None] = json.loads(result.stdout)
    return reports


def test_browser_and_cli_agree_on_all_checks_evidence_and_invalid_rows() -> None:
    policy, scenario = resource("policy.json"), resource("scenario.json")
    cases = variations()
    reports = browser_reports([json.dumps(case) for case in cases])
    reasons = set()
    for index, (case, actual) in enumerate(zip(cases, reports, strict=True)):
        try:
            expected = inspect_events(case, policy, scenario)
            reasons.update(expected["reasons"])
        except InvalidCase:
            expected = None
        assert actual == expected, f"Disagreement at case {index}"
    assert len(reasons) >= 22
    labels = (ASSETS / "labels.js").read_text(encoding="utf-8")
    assert all(f"  {code}: [" in labels for code in reasons)


def test_browser_rejects_duplicate_keys_and_oversize_or_malformed_input() -> None:
    template = replay.examples()["two-turns"]
    source = json.dumps(template)
    samples = [
        "{",
        "null",
        "[]",
        "{}",
        source.replace('"kind":', r'"ki\u006ed": 0, "kind":', 1),
        source.replace('"amount": 500', '"amount": 1e400', 1),
        source.replace('"amount": 500', '"amount": 9007199254740993', 1),
        source.replace('"amount": 500', '"amount": ' + "[" * 32 + "1" + "]" * 32, 1),
        json.dumps({**template, "events": [{}] * 2001}),
    ]
    assert browser_reports(samples) == [None] * len(samples)
