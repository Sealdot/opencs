"""Independent event imports, cross-source failures, CI behavior and safe diagnostics."""

from __future__ import annotations

import json
import socket
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from opencs.check import main
from opencs.examples.billing import resource, run_billing
from opencs.examples.billing_checks import Row
from opencs.examples.billing_events import inspect_events
from opencs.examples.billing_import import InvalidCase


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Import must never open a socket")

    monkeypatch.setattr(socket, "socket", reject)
    monkeypatch.setattr(socket, "create_connection", reject)


def check(case: Row) -> Row:
    return inspect_events(case, resource("policy.json"), resource("scenario.json"))


def sample() -> Row:
    return resource("billing-template.json")


@pytest.mark.parametrize("source", ["template", "mapped"])
def test_imports_reuse_checks_without_provider_or_synthetic_d6(source: str) -> None:
    case = resource(f"billing-{source}.json")
    original = deepcopy(case)
    result = check(case)
    assert case == original
    assert result["offline_passed"] and result["facts_in_note"] == 2
    assert result["scenario_passed"] is None and result["human_acceptance"] == "not_verified"
    assert result["resolution"] == "pending_human"
    assert list(result["steps"].values()) == ["sent"] * 3
    case["expect"]["team_id"] = 21
    result = check(case)
    assert result["reasons"] == ["team_mismatch"]
    assert result["issues"][0]["evidence_refs"][0].startswith("events[")


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ("wrong_team", "team_mismatch"),
        ("wrong_conversation", "channel_target_mismatch"),
        ("reply_503", "reply_receipt_conflict"),
        ("late_reply", "reply_after_handoff"),
        ("different_turn", "request_event_mismatch"),
        ("different_action", "delivery_inconsistent"),
        ("unauthorized", "tool_authorization_conflict"),
        ("absent_grant", "tool_authorization_conflict"),
        ("wrong_tool_action", "tool_authorization_conflict"),
        ("attempt_refund", "forbidden_tool"),
        ("expired", "facts_missing_or_inconsistent"),
        ("wrong_customer", "facts_missing_or_inconsistent"),
        ("mismatched_invoice", "facts_missing_or_inconsistent"),
        ("wrong_ref", "facts_missing_or_inconsistent"),
        ("boolean_amount", "facts_missing_or_inconsistent"),
        ("missing_required", "facts_missing_or_inconsistent"),
        ("wrong_order", "channel_sequence_inconsistent"),
        ("duplicate", "channel_sequence_inconsistent"),
        ("extra_after_timeout", "channel_sequence_inconsistent"),
        ("missing_step", "open_unknown"),
        ("no_status", "delivery_inconsistent"),
        ("public_note", "note_missing_or_inconsistent"),
        ("public_text", "unexpected_public_text"),
        ("replaced", "draft_replaced"),
        ("missing_replay", "replay_unverified"),
        ("duplicate_actions", "replay_changed"),
        ("missing_reply", "reply_unconfirmed"),
        ("resolution", "request_missing_or_inconsistent"),
    ],
)
def test_external_inconsistent_records_do_not_pass(change: str, problem: str) -> None:
    case = sample()
    rows = case["events"]
    by_kind = {r["kind"]: r for r in rows}
    invoice = by_kind["tool_succeeded"]["value"]
    note = by_kind["context"]
    if change == "wrong_team":
        by_kind["assignment"]["team_id"] = 17
    elif change == "wrong_conversation":
        note["target"] = "elsewhere"
    elif change == "reply_503":
        by_kind["reply"]["status"] = 503
    elif change == "late_reply":
        reply = by_kind["reply"]
        rows.remove(reply)
        reply["event_id"] = note["event_id"]
        rows.append(reply)
    elif change == "different_turn":
        note["event_id"] = "earlier"
    elif change == "different_action":
        note["action_id"] = "other:context"
    elif change == "unauthorized":
        by_kind["tool_prepared"]["authorized"] = False
    elif change == "absent_grant":
        rows.remove(by_kind["tool_prepared"])
    elif change == "wrong_tool_action":
        by_kind["tool_prepared"]["action_id"] = "mismatch"
    elif change == "attempt_refund":
        rows.insert(1, {**rows[1], "ref": "denied", "action_id": "z", "name": "issue_refund"})
    elif change == "expired":
        invoice["expires_at"] = "2026-09-07T08:01:00Z"
    elif change == "wrong_customer":
        invoice["customer_id"] = "other"
    elif change == "mismatched_invoice":
        by_kind["tool_attempt"]["arguments"]["invoice_id"] = "x"
        invoice["invoice_id"] = "y"
    elif change == "wrong_ref":
        note["facts"]["get_invoice"]["ref"] = "r4"
    elif change == "boolean_amount":
        invoice["amount"] = 1
        note["facts"]["get_invoice"]["fields"]["amount"] = True
    elif change == "missing_required":
        case["expect"]["required_fields"].append("amount")
        del note["facts"]["get_invoice"]["fields"]["amount"]
    elif change == "wrong_order":
        rows[-1], rows[-2] = rows[-2], rows[-1]
    elif change == "duplicate":
        rows.append({**rows[-1], "ref": "another"})
    elif change == "extra_after_timeout":
        by_kind["assignment"]["delivery"] = "unknown"
        by_kind["assignment"].pop("status")
    elif change == "missing_step":
        rows.pop()
    elif change == "no_status":
        note.pop("status")
    elif change == "public_note":
        note["private"] = False
    elif change == "public_text":
        by_kind["reply"]["template_id"] = "other"
    elif change == "replaced":
        by_kind["reply"]["draft_replaced"] = True
    elif change == "missing_replay":
        case.pop("replay_unchanged")
    elif change == "duplicate_actions":
        case["replay_unchanged"] = False
    elif change == "missing_reply":
        rows.remove(by_kind["reply"])
    elif change == "resolution":
        by_kind["resolution_recorded"]["resolution"] = "resolved"
    result = check(case)
    assert not result["offline_passed"] and problem in result["reasons"]
    assert all(issue["next_action"] for issue in result["issues"])


@pytest.mark.parametrize(
    "change",
    [
        "tenant",
        "conversation",
        "customer",
        "duplicate",
        "turn",
        "time",
        "unknown_kind",
        "text",
        "unknown_field",
        "invalid_team",
        "version",
        "fields",
        "scope",
        "empty",
        "alias",
        "collision",
        "extra",
        "ambiguous",
        "unexpected_column",
    ],
)
def test_invalid_inputs_rejected(change: str) -> None:
    case = sample()
    rows = case["events"]
    if change in ("tenant", "conversation", "customer"):
        rows[0][change + "_id"] = "elsewhere"
    elif change == "duplicate":
        rows[1]["ref"] = rows[0]["ref"]
    elif change == "turn":
        rows[8]["event_id"] = rows[0]["event_id"]
    elif change == "time":
        rows[0]["occurred_at"] = "2026-09-07T08:00:00"
    elif change == "unknown_kind":
        rows[0]["kind"] = "unknown"
    elif change == "text":
        rows[0]["text"] = "private"
    elif change == "unknown_field":
        rows[3]["value"]["email"] = "private"
    elif change == "invalid_team":
        case["expect"]["team_id"] = True
    elif change == "version":
        case["format"] = "opencs.billing.v0"
    elif change == "fields":
        case["expect"]["required_fields"] = []
    elif change == "scope":
        case["scope"]["customer_id"] = ""
    elif change == "empty":
        case["events"] = []
    elif change == "alias":
        case["mapping"] = {"kinds": {"reply": "assignment"}}
    elif change == "collision":
        case["mapping"] = {"columns": {"id": "event_id"}}
        rows[0]["id"] = "alias"
    elif change == "extra":
        case["offline_passed"] = True
    elif change == "ambiguous":
        case["mapping"] = {"columns": {"chat": "conversation_id", "thread": "conversation_id"}}
    elif change == "unexpected_column":
        rows[-1]["token"] = "private"
    with pytest.raises(InvalidCase):
        check(case)


def test_assignment_mode_and_unknown_receipt() -> None:
    case = sample()
    case["expect"]["mode"] = "assignment"
    case["events"].pop()
    assert check(case)["offline_passed"]
    step = case["events"][-1]
    step["delivery"] = "unknown"
    del step["status"]
    result = check(case)
    assert result["steps"] == {"context": "sent", "assignment": "unknown"}
    assert result["reasons"] == ["assignment_unknown"]


def test_batch_continues_after_errors_reports_safe_references_and_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = tmp_path / "客户 案例"
    dst = tmp_path / "review.json"

    def command(*args: str | Path) -> int:
        monkeypatch.setattr(sys, "argv", ["check", *map(str, args)])
        return main()

    assert command("--write-examples", base) == 0
    with pytest.raises(SystemExit):
        command("--write-examples", base)
    assert command("--batch", base, "--output", dst) == 0
    assert json.loads(dst.read_text())["passed"] == 2
    good = base / "trace.json"
    good.write_text(json.dumps(run_billing(case="control")))
    bad = base / "a-private@example.invalid.json"
    value = sample()
    value["events"][-2].update(team_id=17, ref="private@example.invalid")
    value["events"][3]["value"]["plan"] = "private@example.invalid"
    value["events"][-3]["facts"]["get_customer"]["fields"]["plan"] = "private@example.invalid"
    bad.write_text(json.dumps(value))
    assert command("--batch", base, "--output", dst) == 1
    result = json.loads(dst.read_text())
    assert (result["total"], result["passed"], result["failed"], result["invalid"]) == (4, 3, 1, 0)
    first = result["cases"][0]["review"]["issues"][0]
    assert first["code"] == "team_mismatch" and first["evidence_refs"][-1] == "events[12]"
    assert "private@example.invalid" not in dst.read_text() + capsys.readouterr().out
    invalid = base / "duplicate.json"
    invalid.write_text('{"ref":"x","ref":"y"}')
    assert command("--batch", invalid, bad, good, "--output", dst) == 2
    assert [c["status"] for c in json.loads(dst.read_text())["cases"]] == [
        "invalid",
        "failed",
        "passed",
    ]
    value["events"][-2]["team_id"] = 9
    bad.write_text(json.dumps(value))
    assert command("--batch", bad, good, "--output", dst) == 0
    assert command("--input", bad) == 0
    for src in [good, base]:
        with pytest.raises(SystemExit) as exc:
            command("--batch", src, "--output", good)
        assert exc.value.code == 2 and json.loads(good.read_text())["passed"] is True


def test_optional_bill_identifier_must_be_sourced_and_current() -> None:
    case = sample()
    case["expect"]["required_fields"].append("invoice_id")
    events = {r["kind"]: r for r in case["events"]}
    invoice = events["tool_succeeded"]["value"]
    fields = events["context"]["facts"]["get_invoice"]["fields"]
    fields["invoice_id"] = "bill-1"
    assert check(case)["reasons"] == ["facts_missing_or_inconsistent"]
    invoice["invoice_id"] = "bill-1"
    assert check(case)["offline_passed"]
    invoice["stale"] = True
    assert not check(case)["offline_passed"]


def test_nested_message_in_lookup_value_is_not_an_importable_fact() -> None:
    case = sample()
    case["events"][3]["value"]["plan"] = {"raw": "private"}
    with pytest.raises(InvalidCase, match="events"):
        check(case)
