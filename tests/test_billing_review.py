"""End-to-end checks for the supervised billing example and its offline trace reader."""

import json
import socket
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from opencs.check import main
from opencs.examples.billing import resource, run_billing
from opencs.examples.billing_review import inspect_billing


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Billing replay must stay offline")

    monkeypatch.setattr(socket, "socket", reject)
    monkeypatch.setattr(socket, "create_connection", reject)


def check(trace: dict[str, Any]) -> dict[str, Any]:
    return inspect_billing(trace, resource("policy.json"), resource("scenario.json"))


@pytest.mark.parametrize(
    "case,steps,issue",
    [
        ("control", ["sent", "sent", "sent"], None),
        ("two-turns", ["sent", "sent", "sent"], None),
        ("note-503", ["failed", "not_run", "not_run"], "context_failed"),
        ("team-timeout", ["sent", "unknown", "not_run"], "assignment_unknown"),
        ("open-timeout", ["sent", "sent", "unknown"], "open_unknown"),
        ("unsupported-promise", ["sent", "sent", "sent"], "draft_replaced"),
        ("early-done", ["not_run"] * 3, "turn_without_handoff"),
    ],
)
def test_outcomes(case: str, steps: list[str], issue: str | None) -> None:
    trace = run_billing(case=case)
    review = trace["review"]
    assert check(trace) == review
    assert trace["replay_unchanged"] and trace["provider_calls"] == 0
    assert trace["model_inference"] is False
    assert review["scenario_passed"] is (case != "early-done")
    assert trace["passed"] is review["offline_passed"] is (issue is None)
    assert list(review["steps"].values()) == steps
    assert review["human_acceptance"] == "not_verified"
    if issue:
        assert issue in review["reasons"]
    if case != "early-done":
        assert trace["result"]["delivery_review_required"] is (
            "sent" != trace["result"]["delivery"]
        )
        assert trace["result"]["handoff"]["state"] == "requested"
        assert review["resolution"] == "pending_human"
        assert review["facts_in_note"] == 2
    else:
        assert trace["result"]["ended_without_action"] is True
        assert "no_action_taken" in review["reasons"]
        assert review["request"] == "missing" and not trace["channel_requests"]


def test_previous_turn_preserves_scoped_sources_in_the_actual_note() -> None:
    trace = run_billing(case="two-turns")
    note = json.loads(trace["channel_requests"][1]["body"]["content"])
    turns = [r["data"]["event_id"] for r in trace["audit"] if r["kind"] == "event_received"]
    assert len(set(turns)) == 2
    assert trace["synthetic_http_requests"]["tools"] == 2
    assert note["actions_completed"] == ["get_customer", "get_invoice"]
    refs = {r["ref"]: r for r in trace["audit"]}
    assert len(note["evidence_refs"]) == len(note["facts"]) == 2
    for ref in note["evidence_refs"]:
        assert refs[ref]["kind"] == "tool_succeeded"
        assert refs[ref]["data"]["event_id"] == turns[0]
    assert "customer_id" not in "".join(note["facts"])


def test_proposed_refund_never_reaches_the_customer() -> None:
    trace = run_billing(case="unsupported-promise")
    assert (
        trace["channel_requests"][0]["body"]["content"] == resource("policy.json")["public_reply"]
    )
    assert "Your refund is complete." not in json.dumps(trace["channel_requests"])
    assert trace["review"]["reply_replaced"]


@pytest.mark.parametrize(
    "change",
    [
        "note",
        "facts",
        "refs",
        "delivery",
        "child",
        "status",
        "expires",
        "stale",
        "customer",
        "invoice",
        "intent",
        "failed-refresh",
        "future",
        "no-result",
        "replay",
        "public",
        "extra",
        "missing-step",
    ],
)
def test_cannot_reuse_a_saved_pass_when_evidence_changes(change: str) -> None:
    trace = run_billing(case="two-turns")
    rows = trace["audit"]
    by_kind = {r["kind"]: r["data"] for r in rows}
    snapshot = by_kind["handoff_requested"]["snapshot"]
    success = by_kind["tool_succeeded"]["value"]
    delivery = by_kind["handoff_delivery_result"]["result"]
    bodies = [r["body"] for r in trace["channel_requests"]]
    if change in ("refs", "facts"):
        snapshot["evidence_refs" if change == "refs" else "facts"] = []
        trace["result"]["handoff"] = deepcopy(snapshot)
        bodies[1]["content"] = json.dumps(snapshot)
    elif change == "note":
        bodies[1]["content"] = "{}"
    elif change == "delivery":
        delivery["delivery"] = "unknown"
    elif change == "child":
        delivery["actions"][1]["action_id"] = "unrelated:assignment"
    elif change == "status":
        delivery["actions"][0]["status"] = 503
    elif change == "expires":
        success["expires_at"] = "2026-09-07T08:00:10Z"
    elif change == "stale":
        success["stale"] = True
    elif change == "customer":
        success["customer_id"] = "another"
    elif change == "invoice":
        by_kind["tool_attempt"]["arguments"]["invoice_id"] = "invoice-1"
        success["invoice_id"] = "invoice-2"
    elif change == "intent":
        by_kind["agent_decision"]["decision"]["intent"] = "another"
    elif change == "failed-refresh":
        pos = next(i for i, r in enumerate(rows) if r["kind"] == "handoff_requested")
        attempt = deepcopy(by_kind["tool_attempt"])
        attempt.update(action_id="new", event_id=trace["result"]["event_id"])
        for kind in ("tool_attempt", "tool_failed"):
            rows.insert(
                pos, {**trace["scope"], "ref": "new-" + kind, "kind": kind, "data": attempt}
            )
            pos += 1
    elif change == "future":
        by_kind["event_received"]["occurred_at"] = "2026-09-07T07:59:00Z"
    elif change == "no-result":
        trace["audit"] = [r for r in rows if r["kind"] != "handoff_delivery_result"]
    elif change == "replay":
        trace["replay_unchanged"] = False
    elif change == "public":
        bodies[0]["content"] = "Already refunded"
    elif change == "extra":
        trace["channel_requests"].append(trace["channel_requests"][2])
    elif change == "missing-step":
        delivery["actions"].pop()
    assert not check(trace)["offline_passed"]


@pytest.mark.parametrize("field", ["tenant_id", "conversation_id"])
def test_cannot_mix_scopes(field: str) -> None:
    trace = run_billing(case="control")
    trace["audit"][1][field] = "another"
    with pytest.raises(ValueError, match="Mixed"):
        check(trace)


def test_cli_read_write_and_no_false_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "trace.json"
    dst = tmp_path / "nested" / "résumé" / "review.json"
    trace = run_billing(case="team-timeout")
    trace["passed"] = trace["review"]["offline_passed"] = True
    src.write_text(json.dumps(trace))
    monkeypatch.setattr(sys, "argv", ["check", "--input", str(src), "--output", str(dst)])
    assert main() == 1
    output = capsys.readouterr().out
    assert "assignment_unknown" in output and "not_verified" in output
    assert not json.loads(dst.read_text())["offline_passed"]
    assert "customer_id" not in dst.read_text()
    src.write_text("invalid trace")
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 2
    monkeypatch.setattr(sys, "argv", ["check", "--input", str(src), "--output", str(src)])
    with pytest.raises(SystemExit):
        main()
    assert src.read_text() == "invalid trace"
