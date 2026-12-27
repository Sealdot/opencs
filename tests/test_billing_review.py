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


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("note_target", "channel_target_mismatch"),
        ("public_503", "reply_receipt_conflict"),
        ("after_request", "reply_after_handoff"),
        ("unauthorized", "tool_authorization_conflict"),
        ("missing_authorization", "tool_authorization_conflict"),
        ("wrong_action", "reply_receipt_conflict"),
        ("wrong_method", "channel_target_mismatch"),
        ("missing_http_audit", "channel_sequence_inconsistent"),
        ("wrong_event", "delivery_inconsistent"),
        ("result_before_preparation", "delivery_inconsistent"),
        ("wrong_turn", "tool_authorization_conflict"),
        ("wrong_team", "team_mismatch"),
    ],
)
def test_recheck_contradictory_evidence(mutation: str, reason: str) -> None:
    trace = run_billing(case="control")
    rows = trace["audit"]
    by_kind = {r["kind"]: r["data"] for r in rows}
    requests = trace["channel_requests"]
    if mutation == "note_target":
        requests[1]["url"] = requests[1]["url"].replace("/42/", "/99/")
    elif mutation == "public_503":
        by_kind["output_result"]["result"]["status"] = 503
    elif mutation == "after_request":
        start = next(i for i, r in enumerate(rows) if r["kind"] == "output_prepared")
        public = rows[start : start + 3]
        del rows[start : start + 3]
        pos = next(i for i, r in enumerate(rows) if r["kind"] == "handoff_delivery_prepared")
        rows[pos:pos] = public
    elif mutation == "unauthorized":
        by_kind["tool_prepared"]["authorized"] = False
    elif mutation == "missing_authorization":
        trace["audit"] = [r for r in rows if r["kind"] != "tool_prepared"]
    elif mutation == "wrong_action":
        by_kind["output_result"]["result"]["action_id"] = "other"
    elif mutation == "wrong_method":
        requests[1]["method"] = "GET"
    elif mutation == "missing_http_audit":
        trace["audit"] = [r for r in rows if r["kind"] != "channel_http_prepared"]
    elif mutation == "wrong_event":
        for kind in ("handoff_delivery_prepared", "handoff_delivery_result"):
            by_kind[kind]["event_id"] = "other"
    elif mutation == "result_before_preparation":
        pos = next(i for i, r in enumerate(rows) if r["kind"] == "handoff_delivery_prepared")
        rows.insert(pos, rows.pop())
    elif mutation == "wrong_turn":
        by_kind["tool_succeeded"]["event_id"] = "other"
    else:
        requests[2]["body"]["team_id"] = 17
    result = check(trace)
    assert result["scenario_passed"] is True
    assert result["offline_passed"] is False
    issue = next(i for i in result["issues"] if i["code"] == reason)
    assert issue["next_action"] and issue["evidence_refs"]
    assert set(issue["evidence_refs"]) <= {r["ref"] for r in trace["audit"]}
    if mutation == "after_request":
        assert len(issue["evidence_refs"]) >= 2


@pytest.mark.parametrize(("configured", "actual"), [(9, 9), (17, 17), (17, 9)])
def test_numeric_team_binding_is_independent_of_assignment(configured: int, actual: int) -> None:
    trace = run_billing(case="control")
    rows = {r["kind"]: r["data"] for r in trace["audit"]}
    snapshot = rows["handoff_requested"]["snapshot"]
    snapshot["to"]["id"] = str(configured)
    rows["handoff_delivery_prepared"]["target"] = deepcopy(snapshot["to"])
    trace["result"]["handoff"] = deepcopy(snapshot)
    trace["channel_requests"][1]["body"]["content"] = json.dumps(snapshot)
    trace["channel_requests"][2]["body"]["team_id"] = actual
    review = check(trace)
    assert review["offline_passed"] is (configured == actual)
    assert ("team_mismatch" in review["reasons"]) is (configured != actual)


def test_private_brief_uses_only_confirmed_facts_and_marks_gaps() -> None:
    trace = run_billing(case="two-turns")
    note = trace["channel_requests"][1]["body"]["content"]
    snapshot = json.loads(note)
    assert list(snapshot)[0] == "summary"
    brief = snapshot["summary"]
    assert "Billing dispute" in brief and "Duplicate charge flagged" in brief
    assert "enterprise" in brief and "amount 500" in brief
    assert "invoice ID" in brief and "Human approval" in brief
    assert all(ref in brief for ref in snapshot["evidence_refs"])
    assert "Please send it" not in brief
    assert "500" not in trace["channel_requests"][0]["body"]["content"]
    missing = run_billing(fault="tool-failure")["result"]["handoff"]["summary"]
    assert "Check the invoice" in missing and "amount 500" not in missing
    assert "Duplicate charge flagged" not in missing


@pytest.mark.parametrize(
    ("case", "path", "rejected"),
    [
        ("human-accepted", ["requested", "accepted"], 0),
        ("first-reply", ["requested", "accepted", "in_progress"], 0),
        ("unanswered", ["requested"], 1),
        ("late-callback", ["requested", "failed", "requested"], 1),
    ],
)
def test_synthetic_responsibility_observations(case: str, path: list[str], rejected: int) -> None:
    trace = run_billing(case=case)
    assert trace["passed"] and trace["provider_calls"] == 0
    review = check(json.loads(json.dumps(trace)))
    assert review == trace["review"] and review["human_acceptance"] == "not_verified"
    assert review["resolution"] == "pending_human"
    exercise = review["simulation"]
    assert exercise["states"] == path and exercise["rejected_callbacks"] == rejected
    assert exercise["attempt"] == (2 if case == "late-callback" else 1)
    assert exercise["version"] == len(path)
    assert (exercise["first_reply"] == "simulated") == (case == "first-reply")
    assert (exercise["acceptance"] == "simulated") == ("accepted" in path)
    assert exercise["ai_paused"] and trace["simulation"]["no_new_calls"]
    for callback in trace["simulation"]["callbacks"]:
        assert callback["replay_unchanged"] is True
    assert trace["simulation"]["audit"][-1]["kind"] == "agent_suppressed"
    assert len(trace["channel_requests"]) == 4


@pytest.mark.parametrize(
    "change",
    ["replay", "event", "scope", "missing", "paused", "version", "response", "output", "deleted"],
)
def test_simulated_transitions_require_consistent_evidence(change: str) -> None:
    trace = run_billing(case="first-reply")
    sim = trace["simulation"]
    if change == "replay":
        sim["callbacks"][0]["replay_unchanged"] = False
    elif change == "event":
        sim["audit"][1]["data"]["event_id"] = "other"
    elif change == "scope":
        sim["audit"][1]["tenant_id"] = "elsewhere"
    elif change == "missing":
        sim["callbacks"].pop()
    elif change == "paused":
        sim["follow_up"]["status"] = "completed"
    elif change == "version":
        sim["callbacks"][1]["expected_version"] = 1
    elif change == "response":
        sim["callbacks"][0]["status"] = "rejected"
    elif change == "output":
        sim["no_new_calls"] = False
    else:
        del trace["simulation"]
    result = check(trace)
    assert not result["offline_passed"] and "simulation_inconsistent" in result["reasons"]
    assert "simulation" not in result


def test_summary_must_agree_with_evidence_even_if_all_copies_match() -> None:
    trace = run_billing(case="two-turns")
    request = next(r for r in trace["audit"] if r["kind"] == "handoff_requested")
    snapshot = request["data"]["snapshot"]
    snapshot["summary"] = "Refund complete"
    trace["result"]["handoff"] = deepcopy(snapshot)
    trace["channel_requests"][1]["body"]["content"] = json.dumps(snapshot)
    assert check(trace)["reasons"] == ["summary_inconsistent"]


@pytest.mark.parametrize(
    ("record", "reason"),
    [
        ("resolution_recorded", "request_missing_or_inconsistent"),
        ("output_result", "reply_receipt_conflict"),
        ("agent_requested", "action_mismatch"),
    ],
)
def test_other_turn_cannot_supply_an_action_or_resolution(record: str, reason: str) -> None:
    trace = run_billing(case="two-turns")
    row = next(r for r in trace["audit"] if r["kind"] == record)
    row["data"]["event_id"] = "unrelated"
    assert reason in check(trace)["reasons"]


def test_independent_binding_detects_uniform_request_retargeting() -> None:
    trace = run_billing(case="two-turns")
    for row in trace["audit"]:
        if row["kind"] == "channel_http_prepared":
            row["data"]["url"] = row["data"]["url"].replace("/42/", "/99/")
    for request in trace["channel_requests"]:
        request["url"] = request["url"].replace("/42/", "/99/")
    assert check(trace)["reasons"] == ["channel_target_mismatch"]
