"""Recheck a single ordered runtime trace. D6 still evaluates the original scenario."""

from __future__ import annotations

import json

from opencs.domain.validation import json_value
from opencs.evaluation import evaluate_scenario
from opencs.examples.billing_channel import check_channel
from opencs.examples.billing_checks import Findings, Row, check_tools
from opencs.examples.billing_evidence import billing_summary, project
from opencs.examples.billing_human import SIMULATIONS, inspect_simulation


def _check_decisions(audit: list[Row], findings: Findings) -> None:
    """Correlate action starts with the most recent agent call in a customer turn."""
    starts = {"tool_attempt": "tool", "output_prepared": "reply", "handoff_requested": "handoff"}
    seen: set[str] = set()
    current = None
    call: Row | None = None
    decision: Row | None = None
    for row in audit:
        kind, data = row["kind"], row["data"]
        if kind == "event_received":
            current = data["event_id"]
            call = decision = None
        elif kind == "agent_requested":
            call = row
            decision = None
            key = data["action_id"]
            if (
                not isinstance(key, str)
                or not key.strip()
                or key in seen
                or data["event_id"] != current
            ):
                findings.add("action_mismatch", row)
            seen.add(key)
        elif kind == "agent_decision":
            if not call or decision or data["event_id"] != current:
                findings.add("action_mismatch", row)
            decision = row
        elif kind in starts:
            if not call or not decision:
                findings.add("action_mismatch", row)
                continue
            action = decision["data"]["decision"]["action"]
            expected = call["data"]["action_id"]
            if (
                action["type"] != starts[kind]
                or data["event_id"] != current
                or (
                    kind == "handoff_requested"
                    and (
                        data["snapshot"]["id"] != "ho_" + expected
                        or data["snapshot"]["reason"]["code"] != action["reason"]
                        or data["snapshot"]["intent"]["primary"]
                        != decision["data"]["decision"]["intent"]
                    )
                )
                or (kind != "handoff_requested" and data["action_id"] != expected)
                or (
                    kind == "tool_attempt"
                    and (data["name"] != action["name"] or data["arguments"] != action["arguments"])
                )
            ):
                findings.add("action_mismatch", call, decision, row)
            call = decision = None


def inspect_billing(report: Row, config: Row, scenario: Row) -> Row:
    """Ignore saved pass flags. The caller must still authenticate the source."""
    json_value(report)
    if "trace_version" in report and report["trace_version"] != 3:
        raise ValueError("Unsupported billing trace version")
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
    findings = Findings(audit)
    check_tools(audit, config["allowed_tools"], findings)
    _check_decisions(audit, findings)
    requests = [r for r in audit if r["kind"] == "handoff_requested"]
    request = requests[0] if len(requests) == 1 else {}
    snapshot: Row = {}
    evidence: list[Row] = []
    if request:
        data = request["data"]
        snapshot = data["snapshot"]
        if data["event_id"] != result["event_id"]:
            findings.add("request_event_mismatch", request)
        prior = audit[: findings.positions[id(request)]]
        turns = [r["data"] for r in prior if r["kind"] == "event_received"]
        if turns:
            evidence = project(
                prior, data["event_id"], snapshot["customer"]["id"], turns[-1]["occurred_at"]
            )
    if not snapshot or result.get("handoff") != snapshot:
        findings.add("request_missing_or_inconsistent", *requests)
    if request:
        resolutions = [r for r in audit if r["kind"] == "resolution_recorded"]
        if (
            len(resolutions) != 1
            or findings.positions[id(resolutions[0])] < findings.positions[id(request)]
            or resolutions[0]["data"]["event_id"] != request["data"]["event_id"]
            or snapshot.get("attempt") != 1
            or snapshot.get("version") != 1
        ):
            findings.add("request_missing_or_inconsistent", request, *resolutions)
        if report.get("trace_version") == 3 and snapshot["summary"] != billing_summary(
            snapshot["intent"]["primary"], evidence
        ):
            findings.add("summary_inconsistent", request)
    steps = check_channel(report, request, config, findings)
    notes = [r["body"] for r in report["channel_requests"] if r["body"].get("private") is True]
    note_matches = len(notes) == 1 and json.loads(notes[0]["content"]) == snapshot
    if not note_matches:
        findings.add("note_missing_or_inconsistent", *requests)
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
        findings.add("facts_missing_or_inconsistent", *requests)
    replaced = False
    for row in audit:
        if row["kind"] == "reply_replaced":
            replaced = True
            findings.add("draft_replaced", row)
        if row["kind"] == "agent_decision":
            action = row["data"]["decision"]["action"]
            if action["type"] == "reply" and action["text"] != config["public_reply"]:
                findings.add("draft_replaced", row)
    if result.get("ended_without_action") is True:
        findings.add("no_action_taken", *audit[-1:])
    if result.get("status") != "pending_human":
        findings.add("turn_without_handoff", *audit[-1:])
    if not evaluated["passed"]:
        refs = {
            ref
            for a in evaluated["evaluation"]["assertions"]
            if a["status"] != "pass"
            for ref in a["evidence_refs"]
        }
        findings.add("scenario_failed", *(r for r in audit if r["ref"] in refs))
    if report.get("replay_unchanged") is not True:
        findings.add(
            "replay_changed" if report.get("replay_unchanged") is False else "replay_unverified"
        )
    simulation = {}
    if report.get("case") in SIMULATIONS or "simulation" in report:
        try:
            simulation = inspect_simulation(report)
        except (KeyError, IndexError, TypeError, ValueError):
            findings.add("simulation_inconsistent", *requests)
    return {
        **findings.report(),
        **({"simulation": simulation} if simulation else {}),
        "scenario_passed": evaluated["passed"],
        "request": "requested" if snapshot.get("state") == "requested" else "missing",
        "steps": steps,
        "facts_in_note": len(snapshot.get("facts", [])) if note_matches else 0,
        "facts_required": len(scenario["expect"]["tools"]["required"]),
        "reply_replaced": replaced,
        "human_acceptance": "not_verified",
        "resolution": "pending_human" if result["resolution"] == "pending_human" else None,
    }
