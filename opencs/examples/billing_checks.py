"""Shared evidence checks for the billing demo and de-identified event exports."""

from __future__ import annotations

import re
from typing import Any

type Row = dict[str, Any]

_ADVICE = {
    "handoff_event_conflict": "Check the callback event ID and its original payload.",
    "handoff_id_mismatch": "Match the callback to the original handoff request.",
    "handoff_source_mismatch": "Verify explicit pickup or service evidence and its source.",
    "handoff_attempt_mismatch": "Check which handoff attempt produced this callback.",
    "handoff_version_mismatch": "Compare expected and actual handoff versions.",
    "handoff_transition_invalid": "Check the state sequence and explicit pickup before service.",
    "handoff_failed": "Review the failed handoff before starting a new attempt.",
    "handoff_cancelled": "Confirm cancellation and responsibility. Keep AI paused.",
    "tool_authorization_conflict": "Match attempt, grant and result by turn and action.",
    "forbidden_tool": "Inspect the tool attempt and enforce the billing allowlist.",
    "reply_after_handoff": "Check the pause before sending any queued public reply.",
    "reply_receipt_conflict": "Match the public reply action to its HTTP receipt.",
    "reply_unconfirmed": "Reconcile the public reply before sending anything else.",
    "channel_target_mismatch": "Verify the conversation binding and the recorded request target.",
    "channel_sequence_inconsistent": "Match requests to their preparation records in order.",
    "delivery_inconsistent": "Compare the handoff action with its preparation and receipts.",
    "team_mismatch": "Check the configured team against the actual assignment.",
    "context_failed": "Inspect the rejected private note. Keep the AI paused.",
    "context_unknown": "Check whether the private note already exists before retrying.",
    "assignment_failed": "Inspect the team assignment failure. Preserve the existing note.",
    "assignment_unknown": "Check team ownership before retrying. Do not resend the note.",
    "open_failed": "Inspect why the conversation could not be opened.",
    "open_unknown": "Confirm conversation status before taking another action.",
    "draft_replaced": "Compare the draft with the approved billing reply.",
    "unexpected_public_text": "Check the public reply against the approved template.",
    "facts_missing_or_inconsistent": "Match note fields and references to authorized queries.",
    "summary_inconsistent": "Rebuild the private brief from scoped query evidence.",
    "action_mismatch": "Match the action to the agent decision for that turn.",
    "note_missing_or_inconsistent": "Compare the submitted private note with the handoff.",
    "replay_unverified": "Record an unchanged replay before approving the case.",
    "replay_changed": "Check the duplicate event for repeated actions or changed results.",
    "no_action_taken": "Check why the agent ended without investigating.",
    "turn_without_handoff": "Check the last customer turn for the required handoff.",
    "scenario_failed": "Inspect the failed scenario assertion and its evidence.",
    "request_missing_or_inconsistent": "Check the request, reason and pending resolution.",
    "request_event_mismatch": "Match every action to its originating turn.",
    "simulation_inconsistent": "Inspect the synthetic callbacks, version and pause state.",
}


class Findings:
    """Keep only codes, safe record locators and fixed remediation text in CI output."""

    def __init__(self, rows: list[Row], source: str = "audit") -> None:
        self.positions = {id(row): i for i, row in enumerate(rows)}
        self.source = source
        self._issues: dict[str, tuple[int, list[str]]] = {}
        self._occurrences: dict[str, list[Row]] = {}

    def ref(self, row: Row) -> str:
        return f"{self.source}[{self.positions[id(row)]}]"

    def add(
        self, code: str, *rows: Row, missing: str | None = None, expected: str = "match"
    ) -> None:
        if self.source == "audit" and code in self._issues:
            return
        refs = []
        for row in rows:
            ref = row.get("ref")
            if (
                self.source != "audit"
                or not isinstance(ref, str)
                or not re.fullmatch(r"audit:[0-9]{1,10}", ref)
            ):
                ref = f"{self.source}[{self.positions[id(row)]}]"
            refs.append(ref)
        index = max((self.positions[id(r)] for r in rows), default=len(self.positions))
        refs = list(dict.fromkeys(refs))
        self._issues.setdefault(code, (index, refs))
        if self.source == "events":
            target = rows[-1] if rows and not missing else None
            detail = {
                "event_ref": self.ref(target) if target else None,
                "stage": missing or (target["kind"] if target else "replay"),
                "observed": "missing"
                if missing
                else (target["data"].get("delivery", "recorded") if target else "changed"),
                "expected": "recorded" if missing else expected,
                "evidence_refs": refs,
            }
            details = self._occurrences.setdefault(code, [])
            if not details or detail != details[-1]:
                details.append(detail)

    def report(self) -> Row:
        # D6 may cite the first turn when a required action is absent. Prefer a concrete cause.
        codes = sorted(
            self._issues,
            key=lambda code: (
                code == "scenario_failed",
                self._issues[code][0],
                code in ("action_mismatch", "summary_inconsistent"),
            ),
        )
        issues = [
            {
                "code": code,
                **({"occurrences": self._occurrences[code]} if self.source == "events" else {}),
                "evidence_refs": self._issues[code][1],
                "next_action": _ADVICE.get(
                    code, "Check the recorded billing handoff against the case."
                ),
            }
            for code in codes
        ]
        return {"offline_passed": not codes, "reasons": codes, "issues": issues}


def sent(receipt: Row) -> bool:
    status = receipt.get("status")
    return receipt.get("delivery") == "sent" and type(status) is int and 200 <= status < 300


def check_tools(rows: list[Row], allowed: list[str], findings: Findings) -> None:
    """A successful read needs an earlier authorized attempt in this exact turn."""
    actions: dict[str, list[Row]] = {}
    turn = None
    requested = False
    for row in rows:
        kind, data = row["kind"], row["data"]
        if kind == "event_received":
            turn = data["event_id"]
        if kind == "handoff_requested":
            requested = True
        if not kind.startswith("tool_"):
            continue
        if data["name"] not in allowed:
            findings.add("forbidden_tool", row)
        key = data["action_id"]
        chain = actions.setdefault(key, [])
        chain.append(row)
        if (
            not isinstance(key, str)
            or not key.strip()
            or not turn
            or requested
            or data["event_id"] != turn
            or chain[0]["data"]["event_id"] != turn
            or chain[0]["data"]["name"] != data["name"]
        ):
            findings.add("tool_authorization_conflict", *chain[:3])
        if kind == "tool_attempt":
            valid = len(chain) == 1
        elif kind in {"tool_prepared", "tool_denied", "tool_suppressed"}:
            valid = len(chain) == 2 and chain[0]["kind"] == "tool_attempt"
        else:
            valid = (
                kind in {"tool_failed", "tool_succeeded", "tool_unknown"}
                and len(chain) == 3
                and chain[1]["kind"] == "tool_prepared"
            )
        if not valid or (kind == "tool_prepared" and data.get("authorized") is not True):
            findings.add("tool_authorization_conflict", *chain[:3])
    for chain in actions.values():
        if chain[-1]["kind"] in ("tool_attempt", "tool_prepared"):
            findings.add("tool_authorization_conflict", *chain[:3])
