"""Offline billing delivery and note checks. Keep D6 and live acceptance separate."""

from __future__ import annotations

import json
from typing import Any

from opencs.domain.validation import json_value
from opencs.evaluation import evaluate_scenario
from opencs.examples.billing_evidence import project


def _steps(audit: list[dict[str, Any]], snapshot: dict[str, Any], mode: str) -> dict[str, str]:
    names = ["context", "assignment"]
    if mode == "agent_bot":
        names.append("open")
    steps = dict.fromkeys(names, "not_run")
    if not snapshot:
        return steps
    steps["context"] = "unknown"
    deliveries = [x["data"] for x in audit if x["kind"] == "handoff_delivery_result"]
    if len(deliveries) != 1:
        return steps
    record = deliveries[0]
    result = record["result"]
    action = record["action_id"]
    if snapshot["id"] != "ho_" + action or result.get("action_id") != action:
        return steps
    prepared = [r["data"] for r in audit if r["kind"] == "handoff_delivery_prepared"]
    if (
        len(prepared) != 1
        or prepared[0]["action_id"] != action
        or prepared[0]["target"] != snapshot["to"]
        or prepared[0]["event_id"] != record["event_id"]
    ):
        return steps
    children = result.get("actions", [])
    if len(children) > len(names):
        return steps
    for i, name in enumerate(names):
        steps[name] = "unknown"
        if i >= len(children):
            return steps
        child = children[i]
        if child.get("action_id") != f"{action}:{name}":
            return steps
        status = child.get("delivery")
        if status == "failed":
            steps[name] = "failed"
            return steps
        if (
            status != "sent"
            or type(child.get("status")) is not int
            or not 200 <= child["status"] < 300
        ):
            return steps
        steps[name] = "sent"
    if result.get("delivery") != "sent":
        steps[names[-1]] = "unknown"
    return steps


def inspect_billing(
    report: dict[str, Any], config: dict[str, Any], scenario: dict[str, Any]
) -> dict[str, Any]:
    """Recompute from one trusted synthetic run, ignoring saved pass flags and scores."""
    json_value(report)
    scope, mode = report["scope"], report["mode"]
    if mode not in ("assignment", "agent_bot"):
        raise ValueError("Unknown delivery mode")
    tenant, cid = scope["tenant_id"], scope["conversation_id"]
    result = report["result"]
    audit = report["audit"]
    if result.get("conversation_id") != cid or any(
        (r["tenant_id"], r["conversation_id"]) != (tenant, cid) for r in audit
    ):
        raise ValueError("Mixed billing trace")
    evaluated = evaluate_scenario(
        scenario, audit, result["resolution"], tenant_id=tenant, conversation_id=cid
    )
    reasons: list[str] = []
    if result.get("ended_without_action") is True:
        reasons.append("no_action_taken")
    if result.get("status") != "pending_human":
        reasons.append("turn_without_handoff")
    if not evaluated["passed"]:
        reasons.append("scenario_failed")
    if report.get("replay_unchanged") is not True:
        reasons.append("replay_unverified")
    requests = [i for i, row in enumerate(audit) if row["kind"] == "handoff_requested"]
    snapshot: dict[str, Any] = {}
    evidence: list[dict[str, Any]] = []
    if len(requests) == 1:
        pos = requests[0]
        request = audit[pos]["data"]
        snapshot = request["snapshot"]
        if request["event_id"] != result["event_id"]:
            reasons.append("request_event_mismatch")
        prior = audit[:pos]
        turns = [r["data"] for r in prior if r["kind"] == "event_received"]
        if turns:
            evidence = project(
                prior, request["event_id"], snapshot["customer"]["id"], turns[-1]["occurred_at"]
            )
        steps = _steps(audit[pos + 1 :], snapshot, mode)
    else:
        steps = _steps([], {}, mode)
    if not snapshot or result.get("handoff") != snapshot:
        reasons.append("request_missing_or_inconsistent")
    for step, status in steps.items():
        if status in ("failed", "unknown"):
            reasons.append(f"{step}_{status}")
    if snapshot and all(s == "sent" for s in steps.values()) and result.get("delivery") != "sent":
        reasons.append("delivery_inconsistent")

    bodies = [r["body"] for r in report["channel_requests"]]
    notes = [b for b in bodies if b.get("private") is True]
    note_matches = len(notes) == 1 and json.loads(notes[0]["content"]) == snapshot
    if not note_matches:
        reasons.append("note_missing_or_inconsistent")
    names = [item["name"] for item in evidence]
    expected = [
        json.dumps({"tool": item["name"], "result": item["value"]}, sort_keys=True)
        for item in evidence
    ]
    if (
        names != scenario["expect"]["tools"]["required"]
        or names != snapshot.get("actions_completed")
        or expected != snapshot.get("facts")
        or [x["evidence_ref"] for x in evidence] != snapshot.get("evidence_refs")
    ):
        reasons.append("facts_missing_or_inconsistent")
    public = [b for b in bodies if b.get("private") is False]
    if snapshot:
        expected_bodies = [*public, *notes, {"team_id": 9}]
        if mode == "agent_bot":
            expected_bodies.append({"status": "open"})
        if all(s == "sent" for s in steps.values()) and bodies != expected_bodies:
            reasons.append("channel_sequence_inconsistent")
    replaced = any(r["kind"] == "reply_replaced" for r in audit)
    if replaced:
        reasons.append("draft_replaced")
    outputs = [r["data"]["result"] for r in audit if r["kind"] == "output_result"]
    if not public or len(outputs) != len(public) or any(x["delivery"] != "sent" for x in outputs):
        reasons.append("reply_unconfirmed")
    if any(b.get("content") != config["public_reply"] for b in public):
        reasons.append("unexpected_public_text")
    return {
        "offline_passed": not reasons,
        "scenario_passed": evaluated["passed"],
        "request": snapshot.get("state", "missing"),
        "steps": steps,
        "facts_in_note": len(snapshot.get("facts", [])) if note_matches else 0,
        "facts_required": len(scenario["expect"]["tools"]["required"]),
        "reply_replaced": replaced,
        "human_acceptance": "not_verified",
        "resolution": result["resolution"],
        "reasons": reasons,
    }
