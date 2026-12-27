"""Correlate actual outbound requests with the billing runtime's ordered audit."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .billing_checks import Findings, Row, sent

_ENDPOINT = {
    "reply": "messages",
    "context": "messages",
    "assignment": "assignments",
    "open": "toggle_status",
}


def _team(snapshot: Row, config: Row) -> int | None:
    # A configured service records the numeric target. The original demo used a logical name.
    target = snapshot.get("to", {})
    if target.get("type") != "human_team":
        return None
    value = target.get("id")
    if value == "billing":
        return int(config["team_id"])
    if isinstance(value, str) and re.fullmatch("[1-9][0-9]*", value):
        return int(value)
    return None


def _delivery(
    rows: list[Row], request: Row, mode: str, result: Row, findings: Findings
) -> tuple[dict[str, str], list[tuple[str, str]]]:
    names = ["context", "assignment"] + (["open"] if mode == "agent_bot" else [])
    steps = dict.fromkeys(names, "not_run")
    expected: list[tuple[str, str]] = []
    if not request:
        return steps, expected
    snapshot = request["data"]["snapshot"]
    steps["context"] = "unknown"
    prepared = [r for r in rows if r["kind"] == "handoff_delivery_prepared"]
    deliveries = [r for r in rows if r["kind"] == "handoff_delivery_result"]
    if len(prepared) != 1 or len(deliveries) != 1:
        findings.add("delivery_inconsistent", request, *prepared, *deliveries)
        return steps, expected
    start, end = prepared[0], deliveries[0]
    start_data, end_data = start["data"], end["data"]
    receipt = end_data["result"]
    action = end_data["action_id"]
    positions = findings.positions
    if (
        not positions[id(request)] < positions[id(start)] < positions[id(end)]
        or snapshot["id"] != "ho_" + action
        or start_data["action_id"] != action
        or receipt.get("action_id") != action
        or start_data["target"] != snapshot["to"]
        or not (start_data["event_id"] == end_data["event_id"] == request["data"]["event_id"])
        or receipt.get("delivery") != result.get("delivery")
        or result.get("delivery_review_required") is not (receipt.get("delivery") != "sent")
    ):
        findings.add("delivery_inconsistent", request, start, end)
    children = receipt.get("actions", [])
    if len(children) > len(names):
        findings.add("delivery_inconsistent", end)
    for i, name in enumerate(names):
        steps[name] = "unknown"
        if i >= len(children):
            break
        child = children[i]
        key = f"{action}:{name}"
        expected.append((key, name))
        if child.get("action_id") != key:
            findings.add("delivery_inconsistent", end)
            break
        if not sent(child):
            if child.get("delivery") == "failed":
                steps[name] = "failed"
            if len(children) != i + 1 or receipt.get("delivery") != steps[name]:
                findings.add("delivery_inconsistent", end)
            break
        steps[name] = "sent"
    else:
        if receipt.get("delivery") != "sent":
            steps[names[-1]] = "unknown"
    for step, status in steps.items():
        if status in ("failed", "unknown"):
            findings.add(f"{step}_{status}", end)
    return steps, expected


def check_channel(report: Row, request: Row, config: Row, findings: Findings) -> dict[str, str]:
    rows, requests = report["audit"], report["channel_requests"]
    scope = report["scope"]
    snapshot = request["data"]["snapshot"] if request else {}
    steps, children = _delivery(rows, request, report["mode"], report["result"], findings)
    http = [r for r in rows if r["kind"] == "channel_http_prepared"]
    replies = [r for r in rows if r["kind"] == "output_prepared"]
    outputs = [r for r in rows if r["kind"] == "output_result"]
    pos = findings.positions
    expected = [(r["data"]["action_id"], "reply") for r in replies] + children
    if not replies or len(outputs) != len(replies):
        findings.add("reply_unconfirmed", *replies, *outputs)
    if (
        len(http) != len(requests)
        or len(http) != len(expected)
        or len({k for k, _ in expected}) != len(expected)
    ):
        findings.add("channel_sequence_inconsistent", *http, *([request] if request else []))

    current = None
    for r in rows:
        data = r["data"]
        if r["kind"] == "event_received":
            current = data["event_id"]
        if r["kind"] in {"output_prepared", "output_result"}:
            if request and pos[id(r)] > pos[id(request)]:
                findings.add("reply_after_handoff", request, r)
            if data["event_id"] != current:
                findings.add("reply_receipt_conflict", r)
    for i, (start, end) in enumerate(zip(replies, outputs, strict=False)):
        prep, record = start["data"], end["data"]
        result = record["result"]
        if (
            i >= len(http)
            or not pos[id(start)] < pos[id(http[i])] < pos[id(end)]
            or prep["target"] != scope
            or prep["event_id"] != record["event_id"]
            or not (prep["action_id"] == record["action_id"] == result.get("action_id"))
            or (result.get("delivery") == "sent" and not sent(result))
        ):
            findings.add("reply_receipt_conflict", start, end)
        if not sent(result):
            findings.add("reply_unconfirmed", end)

    base = report.get("channel_target")
    if report.get("trace_version") == 3 and not base:
        findings.add("channel_target_mismatch", *http[:1])
    team = _team(snapshot, config)
    handoff_rows = [
        r for r in rows if r["kind"] in ("handoff_delivery_prepared", "handoff_delivery_result")
    ]
    for row, outbound, (key, step) in zip(http, requests, expected, strict=False):
        audit, body = row["data"], outbound["body"]
        endpoint = _ENDPOINT[step]
        target, _, operation = outbound["url"].rpartition("/")
        if base is None:
            base = target
        url = urlsplit(target)
        if (
            outbound["method"] != "POST"
            or target != base
            or url.scheme not in ("http", "https")
            or not url.netloc
            or url.query
            or url.fragment
            or not re.search(r"/api/v1/accounts/[1-9][0-9]*/conversations/[1-9][0-9]*$", url.path)
            or audit["url"] != outbound["url"]
            or operation != endpoint
            or audit["operation"] != endpoint
            or any(audit.get(k) != scope[k] for k in ("tenant_id", "conversation_id"))
        ):
            findings.add("channel_target_mismatch", row)
        if audit["action_id"] != key:
            findings.add("channel_sequence_inconsistent", row)
        if step != "reply" and (
            len(handoff_rows) != 2
            or not (pos[id(handoff_rows[0])] < pos[id(row)] < pos[id(handoff_rows[1])])
        ):
            findings.add("delivery_inconsistent", row)
        if step in ("reply", "context"):
            if (
                body.get("private") is not (step == "context")
                or body.get("message_type") != "outgoing"
                or body.get("content_type") != "text"
            ):
                findings.add("channel_sequence_inconsistent", row)
            if step == "reply":
                if request and pos[id(row)] > pos[id(request)]:
                    findings.add("reply_after_handoff", request, row)
                if body.get("content") != config["public_reply"]:
                    findings.add("unexpected_public_text", row)
        elif step == "assignment" and (
            type(body.get("team_id")) is not int or body != {"team_id": team}
        ):
            findings.add("team_mismatch", request, row)
        elif step == "open" and body != {"status": "open"}:
            findings.add("channel_sequence_inconsistent", row)
    return steps
