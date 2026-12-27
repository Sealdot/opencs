"""Assess recorded billing actions without inventing runtime or provider evidence."""

from __future__ import annotations

import json

from .billing_checks import Findings, Row, check_tools, sent
from .billing_evidence import project
from .billing_import import read_events
from .billing_lifecycle import CALLBACKS, lifecycle


def _facts(
    prior: list[Row], note: Row, request: Row, case: Row, findings: Findings, superseded: list[Row]
) -> int:
    turns = [r for r in prior if r["kind"] == "event_received"]
    evidence = (
        project(
            prior,
            request["data"]["event_id"],
            case["scope"]["customer_id"],
            turns[-1]["data"]["occurred_at"],
            superseded=superseded,
        )
        if turns
        else []
    )
    source = {e["name"]: e for e in evidence}
    facts = note["data"]["facts"]
    required = set(case["expect"]["required_fields"])
    verified = 0
    for name, keys in (("get_customer", {"plan"}), ("get_invoice", required - {"plan"})):
        item, fact = source.get(name), facts.get(name)
        if (
            item
            and fact
            and item["evidence_ref"] == fact["ref"]
            and keys <= fact["fields"].keys()
            and all(
                key in item["value"] and json.dumps(item["value"][key]) == json.dumps(value)
                for key, value in fact["fields"].items()
            )
        ):
            verified += 1
        else:
            related = [
                r for r in prior if r["kind"].startswith("tool_") and r["data"]["name"] == name
            ]
            late = [r for r in superseded if r["data"]["name"] == name]
            current = [r for r in related if r not in late]
            cited = [r for r in late if fact and fact["ref"] == r["ref"]]
            findings.add("facts_missing_or_inconsistent", *current[-1:], *cited, note)
    return verified


def inspect_events(case: Row, config: Row, scenario: Row) -> Row:
    rows = read_events(case)
    expect = case["expect"]
    findings = Findings(rows, "events")
    check_tools(rows, config["allowed_tools"], findings)
    human = lifecycle(rows, findings)
    names = ["context", "assignment"] + (["open"] if expect["mode"] == "agent_bot" else [])
    steps = dict.fromkeys(names, "not_run")
    request: Row | None = None
    resolution = None
    turn = None
    replies = 0
    replaced = False
    facts = 0
    stopped = False
    cursor = 0
    actions: set[str] = set()
    receipts: list[Row] = []
    superseded: list[Row] = []
    for row in rows:
        kind, data = row["kind"], row["data"]
        if kind == "event_received":
            turn = data["event_id"]
            if request or data["intent"] != scenario["expect"]["intent"]:
                findings.add("request_event_mismatch", row)
            continue
        if kind in CALLBACKS:
            continue
        if data["event_id"] != turn:
            findings.add("request_event_mismatch", row)
        if kind in {"tool_attempt", "reply", "handoff_requested", "context", "assignment", "open"}:
            if data["action_id"] in actions:
                findings.add("channel_sequence_inconsistent", row)
            actions.add(data["action_id"])
        if kind.startswith("tool_"):
            continue
        if kind == "handoff_requested":
            if request or data["reason"] != config["handoff_reason"]:
                findings.add("request_missing_or_inconsistent", row)
            if data["team_id"] != expect["team_id"]:
                findings.add("team_mismatch", row)
            request = row
            continue
        if kind == "resolution_recorded":
            if (
                not request
                or resolution is not None
                or data["resolution"] != config["expected_resolution"]
            ):
                findings.add("request_missing_or_inconsistent", row)
            resolution = data["resolution"]
            continue
        receipts.append(
            {
                "stage": kind,
                "event_ref": findings.ref(row),
                "delivery": data["delivery"],
                "status": data.get("status"),
                "confirmed": sent(data),
            }
        )
        if data["target"] != expect["external_conversation_id"]:
            findings.add("channel_target_mismatch", row)
        if kind == "reply":
            replies += 1
            if request:
                findings.add("reply_after_handoff", request, row)
            if data["draft_replaced"]:
                findings.add("draft_replaced", row)
                replaced = True
            if data["template_id"] != expect["reply_template"]:
                findings.add("unexpected_public_text", row)
            if not sent(data):
                findings.add(
                    "reply_receipt_conflict" if data["delivery"] == "sent" else "reply_unconfirmed",
                    row,
                )
            continue
        if not request or stopped or cursor >= len(names) or kind != names[cursor]:
            if steps.get(kind) == "not_run":
                steps[kind] = "after_stop" if stopped else "out_of_order"
            findings.add(
                "channel_sequence_inconsistent", row, expected="stop" if stopped else "sequence"
            )
            continue
        if data["action_id"] != request["data"]["action_id"] + ":" + kind:
            findings.add("delivery_inconsistent", request, row)
        if kind == "context":
            if data["private"] is not True:
                findings.add("note_missing_or_inconsistent", row)
            else:
                prior = rows[: findings.positions[id(request)]]
                facts = _facts(prior, row, request, case, findings, superseded)
        if kind == "assignment" and data["team_id"] != expect["team_id"]:
            findings.add("team_mismatch", request, row)
        if kind == "open" and data["state"] != "open":
            findings.add("delivery_inconsistent", row)
        cursor += 1
        if sent(data):
            steps[kind] = "sent"
        else:
            stopped = True
            status = "failed" if data["delivery"] == "failed" else "unknown"
            steps[kind] = status
            if data["delivery"] == "sent":
                findings.add("delivery_inconsistent", row)
            findings.add(f"{kind}_{status}", row)
    if not replies:
        findings.add("reply_unconfirmed", *([request] if request else []), missing="reply")
    if not request:
        findings.add("turn_without_handoff", missing="handoff_requested")
    elif not stopped and cursor < len(names):
        steps[names[cursor]] = "unknown"
        findings.add(f"{names[cursor]}_unknown", request, missing=names[cursor])
    if resolution is None:
        findings.add(
            "request_missing_or_inconsistent",
            *([request] if request else []),
            missing="resolution_recorded",
        )
    if case.get("replay_unchanged") is not True:
        if "replay_unchanged" in case:
            findings.add("replay_changed")
        else:
            findings.add("replay_unverified", missing="replay")
    return {
        **findings.report(),
        "scenario_passed": None,
        "receipts": receipts,
        "superseded_results": [findings.ref(r) for r in superseded],
        "request": "requested" if request else "missing",
        "steps": steps,
        "facts_in_note": facts,
        "facts_required": 2,
        "reply_replaced": replaced,
        "human_acceptance": "not_verified",
        **human,
        "resolution": "pending_human" if resolution == "pending_human" else None,
    }
