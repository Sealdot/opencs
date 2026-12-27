"""Replay scoped, de-identified handoff observations. Never grant runtime authority."""

from __future__ import annotations

from opencs.domain.handoff import TRANSITIONS

from .billing_checks import Findings, Row

# Import kind -> state, required observation source, D3 trigger.
CALLBACKS = {
    "handoff_accepted": ("accepted", "human_acceptance", "human_acceptance"),
    "handoff_in_progress": ("in_progress", "human_reply", "human_service_action"),
    "handoff_failed": ("failed", "failure", "failure"),
    "handoff_retried": ("requested", "retry", "retry"),
    "handoff_completed": ("completed", "completion", "completion"),
    "handoff_cancelled": ("cancelled", "cancellation", "cancellation"),
}


def lifecycle(rows: list[Row], findings: Findings) -> Row:
    """Use the domain edges in file order, retaining old attempts and rejected events."""
    if not any(r["kind"] in CALLBACKS for r in rows):
        return {}
    state, attempt, version = "missing", 0, 0
    request: Row | None = None
    seen: dict[str, Row] = {}
    history: list[Row] = []
    accepted = replied = False
    last_change: Row | None = None
    turns = {r["data"]["event_id"] for r in rows if r["kind"] not in CALLBACKS}
    for row in rows:
        kind, data = row["kind"], row["data"]
        if kind == "handoff_requested" and not request:
            request = row
            state, attempt, version = "requested", 1, 1
        if kind not in CALLBACKS:
            continue
        target, source, trigger = CALLBACKS[kind]
        key = data["event_id"]
        prior = seen.get(key)
        problem = None
        outcome = "applied"
        if key in turns:
            problem = "handoff_event_conflict"
        elif prior:
            if prior["kind"] == kind and prior["data"] == data:
                outcome = "duplicate"
            else:
                problem = "handoff_event_conflict"
        elif not request or data["handoff_id"] != request["data"]["action_id"]:
            problem = "handoff_id_mismatch"
        elif data["source"] != source:
            problem = "handoff_source_mismatch"
        elif data["attempt"] != attempt + int(trigger == "retry"):
            problem = "handoff_attempt_mismatch"
        elif data["expected_version"] != version or data["version"] != version + 1:
            problem = "handoff_version_mismatch"
        elif (state, target, trigger) not in TRANSITIONS:
            problem = "handoff_transition_invalid"
        seen.setdefault(key, row)
        if problem:
            outcome = "rejected"
            anchor = prior or last_change or request
            findings.add(problem, *([anchor] if anchor else []), row)
        elif outcome == "applied":
            state, version, attempt = target, data["version"], data["attempt"]
            last_change = row
            if trigger == "retry":
                accepted = replied = False
            elif target == "accepted":
                accepted = True
            elif target == "in_progress":
                replied = True
        history.append(
            {
                "event_ref": findings.ref(row),
                "outcome": outcome,
                "state": state,
                "attempt": attempt,
                "version": version,
            }
        )
    if state in ("failed", "cancelled") and last_change:
        findings.add("handoff_" + state, last_change)
    return {
        "human_acceptance": "recorded" if accepted else "not_verified",
        "first_reply": "recorded" if replied else "not_verified",
        "lifecycle": {"state": state, "attempt": attempt, "version": version, "history": history},
    }
