"""Offline D2/D3 exercises. No Chatwoot callback grants authority to a human here."""

from __future__ import annotations

from copy import deepcopy

from opencs.application.runtime import Runtime
from opencs.domain import Event, transition_handoff

from .billing_checks import Row

# State proposed by the synthetic caller, trigger, attempt, expected admission.
_ACCEPT = ("accepted", "human_acceptance", 1, True)
SIMULATIONS = {
    "human-accepted": [_ACCEPT],
    "first-reply": [_ACCEPT, ("in_progress", "human_service_action", 1, True)],
    "unanswered": [("accepted", "assignment", 1, False)],
    "late-callback": [
        ("failed", "failure", 1, True),
        ("requested", "retry", 2, True),
        ("accepted", "human_acceptance", 1, False),
    ],
}


def _proposal(previous: Row, state: str, trigger: str, attempt: int) -> Row:
    ref = "first_reply" if trigger == "human_service_action" else trigger
    return {
        **previous,
        "state": state,
        "attempt": attempt,
        "version": previous["version"] + 1,
        "evidence_refs": [*previous["evidence_refs"], f"synthetic:{ref}:{attempt}"],
    }


def simulate(case: str, runtime: Runtime, event: Event, initial: Row) -> Row:
    """Exercise authorized transitions and an additional customer message on the same runtime."""

    def audit() -> list[Row]:
        return runtime.store.list_audit(event.tenant_id, event.conversation_id)

    start = len(audit())
    callbacks = []
    current = deepcopy(initial)
    for i, (state, trigger, attempt, _) in enumerate(SIMULATIONS[case], 1):
        proposed = _proposal(current, state, trigger, attempt)
        event_id = f"synthetic-callback-{i}"
        payload = {
            **event.to_dict(),
            "event_id": event_id,
            "occurred_at": f"2026-09-07T08:0{i}:00Z",
            "event": {
                "type": "handoff_" + state,
                "content_type": "application/json",
                "content": proposed,
            },
            "metadata": {"trigger": trigger, "expected_version": current["version"]},
        }
        callback = Event.from_dict(payload)
        result = runtime.ingest(callback, trusted_tenant=event.tenant_id, can_transition=True)
        before = audit()
        duplicate = runtime.ingest(callback, trusted_tenant=event.tenant_id, can_transition=True)
        callbacks.append(
            {
                "event_id": event_id,
                **payload["metadata"],
                "proposal": proposed,
                "status": result["status"],
                "replay_unchanged": duplicate == result and audit() == before,
            }
        )
        if result["status"] == "handoff_updated":
            current = result["handoff"]
    follow = Event.from_dict(
        {
            **event.to_dict(),
            "event_id": "synthetic-follow-up",
            "occurred_at": "2026-09-07T08:05:00Z",
            "event": {"type": "customer_message", "content_type": "text", "content": "Any update?"},
            "metadata": {},
        }
    )
    paused = runtime.ingest(follow, trusted_tenant=event.tenant_id)
    return {"callbacks": callbacks, "audit": audit()[start:], "follow_up": paused}


def inspect_simulation(report: Row) -> Row:
    """Replay the proposed transitions against the request. Check the audit and pause."""
    case = report["case"]
    steps = SIMULATIONS[case]
    run = report["simulation"]
    rows = run["audit"]
    scope = report["scope"]
    current = report["result"]["handoff"]
    if (
        len(steps) != len(run["callbacks"])
        or len(rows) != 2 * len(steps) + 2
        or current["attempt"] != 1
        or current["version"] != 1
        or current["state"] != "requested"
    ):
        raise ValueError("Incomplete simulation")
    refs = {r["ref"] for r in report["audit"]}
    for row in rows:
        if row["ref"] in refs or any(
            row[key] != scope[key] for key in ("tenant_id", "conversation_id")
        ):
            raise ValueError("Mixed simulation evidence")
        refs.add(row["ref"])
    states = ["requested"]
    rejected = 0
    for i, (step, record) in enumerate(zip(steps, run["callbacks"], strict=True)):
        state, trigger, attempt, admit = step
        proposed = _proposal(current, state, trigger, attempt)
        eid = f"synthetic-callback-{i + 1}"
        received, outcome = rows[2 * i : 2 * i + 2]
        if (
            record["proposal"] != proposed
            or record["trigger"] != trigger
            or record["expected_version"] != current["version"]
            or record["event_id"] != eid
            or record["replay_unchanged"] is not True
            or received["kind"] != "event_received"
            or received["data"]["event_id"] != eid
            or outcome["data"]["event_id"] != eid
        ):
            raise ValueError("Inconsistent callback")
        try:
            transition_handoff(
                current,
                record["proposal"],
                trigger=trigger,
                expected_version=record["expected_version"],
            )
        except ValueError:
            if admit or record["status"] != "rejected" or outcome["kind"] != "handoff_rejected":
                raise ValueError("Unexpected rejected transition") from None
            rejected += 1
        else:
            if (
                not admit
                or record["status"] != "handoff_updated"
                or outcome["kind"] != "handoff_" + state
                or outcome["data"]["snapshot"] != proposed
            ):
                raise ValueError("Unexpected transition")
            current = proposed
            states.append(state)
    follow = run["follow_up"]
    if (
        run["no_new_calls"] is not True
        or follow["status"] != "paused"
        or follow["handoff"] != current
        or follow["conversation_id"] != scope["conversation_id"]
        or follow["resolution"] != "pending_human"
        or follow["event_id"] != "synthetic-follow-up"
        or [r["kind"] for r in rows[-2:]] != ["event_received", "agent_suppressed"]
        or any(r["data"]["event_id"] != follow["event_id"] for r in rows[-2:])
    ):
        raise ValueError("Missing pause evidence")
    return {
        "case": case,
        "states": states,
        "attempt": current["attempt"],
        "version": current["version"],
        "acceptance": "simulated" if "accepted" in states else "not_observed",
        "first_reply": "simulated" if "in_progress" in states else "not_observed",
        "rejected_callbacks": rejected,
        "ai_paused": True,
    }
