"""Project one billing investigation into a minimal, traceable private note."""

from datetime import datetime
from typing import Any

from opencs.domain import Event

# These fields belong to the single-dispute demo. Never copy a full tool payload.
_FIELDS: dict[str, dict[str, type | tuple[type, ...]]] = {
    "get_customer": {"plan": str},
    "get_invoice": {"duplicate_charge": bool, "amount": (int, float), "invoice_id": str},
}


def _current(value: dict[str, Any], at: datetime) -> bool:
    if value.get("stale", False) is not False or value.get("expired", False) is not False:
        return False
    if "expires_at" not in value:
        return True
    try:
        return datetime.fromisoformat(value["expires_at"]) > at
    except (ValueError, TypeError):
        return False


def billing_evidence(event: Event, audit: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Use the current or immediately preceding turn of this one-dispute example.

    A newer attempt supersedes the old result even on failure. Ambiguous identity,
    invoice switches, expired results or a change of intent invalidate carry-over.
    """
    scoped = [
        r
        for r in audit
        if (r["tenant_id"], r["conversation_id"]) == (event.tenant_id, event.conversation_id)
    ]
    return project(scoped, event.event_id, event.customer_id, event.occurred_at)


def project(
    scoped: list[dict[str, Any]],
    event_id: str,
    customer_id: str,
    occurred_at: str,
    *,
    superseded: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    turns = [i for i, r in enumerate(scoped) if r["kind"] == "event_received"]
    if not turns or scoped[turns[-1]]["data"]["event_id"] != event_id:
        return []
    at = datetime.fromisoformat(occurred_at)
    selection: dict[str, dict[str, Any]] = {}
    pending: dict[str, tuple[str, dict[str, Any]]] = {}
    latest: dict[str, str] = {}
    invoice_id: str | None = None
    intent: str | None = None
    start = turns[-2] if len(turns) > 1 else turns[-1]
    for row in scoped[start:]:
        data, kind = row["data"], row["kind"]
        if kind == "event_received":
            if data.get("customer_id") != customer_id or (
                datetime.fromisoformat(data["occurred_at"]) > at
            ):
                return []
            pending.clear()
            latest.clear()
        elif kind == "agent_decision":
            current = data["decision"]["intent"]
            if intent is not None and current != intent:
                selection.clear()
                invoice_id = None
            intent = current
        elif kind == "tool_attempt":
            name = data["name"]
            selection.pop(name, None)
            latest[name] = data["action_id"]
            pending[data["action_id"]] = (name, data["arguments"])
        elif kind in {"tool_failed", "tool_unknown", "tool_denied", "tool_suppressed"}:
            pending.pop(data["action_id"], None)
        elif kind == "tool_succeeded":
            name = data["name"]
            attempt = pending.pop(data["action_id"], None)
            if name not in _FIELDS or not attempt or attempt[0] != name:
                continue
            # Completing an older call cannot reinstate it, even on retry failure.
            if latest.get(name) != data["action_id"]:
                if superseded is not None:
                    superseded.append(row)
                continue
            value = data["value"]
            for source in (attempt[1], value):
                if source.get("customer_id", customer_id) != customer_id:
                    return []
                if "invoice_id" in source:
                    candidate = source["invoice_id"]
                    if not isinstance(candidate, str) or not candidate.strip():
                        return []
                    if invoice_id is not None and candidate != invoice_id:
                        return []
                    invoice_id = candidate
            if not _current(value, at):
                continue
            fields = {
                key: value[key]
                for key, allowed in _FIELDS[name].items()
                if key in value
                and isinstance(value[key], allowed)
                and (allowed is bool or not isinstance(value[key], bool))
                and (not isinstance(value[key], str) or value[key].strip())
            }
            if fields and (name != "get_invoice" or "duplicate_charge" in fields):
                selection[name] = {"name": name, "value": fields, "evidence_ref": row["ref"]}
    return [selection[name] for name in _FIELDS if name in selection]


def billing_summary(intent: str, evidence: list[dict[str, Any]]) -> str:
    """Give the reviewer a short, sourced brief without copying a customer message."""
    sources = {e["name"]: e for e in evidence}
    parts = ["Billing dispute." if intent == "billing_dispute" else "Billing review requested."]
    customer = sources.get("get_customer")
    invoice = sources.get("get_invoice")
    if customer:
        parts.append(f"Plan {customer['value']['plan']} [{customer['evidence_ref']}].")
    else:
        parts.append("Verify the customer plan.")
    if invoice:
        value = invoice["value"]
        finding = (
            "Duplicate charge flagged" if value["duplicate_charge"] else "No duplicate flagged"
        )
        if "amount" in value:
            finding += f", amount {value['amount']}"
        if "invoice_id" in value:
            finding += f", invoice {value['invoice_id']}"
        parts.append(f"{finding} [{invoice['evidence_ref']}].")
    else:
        parts.append("Check the invoice for a duplicate charge.")
    if not invoice or "invoice_id" not in invoice["value"]:
        parts.append("Verify the missing invoice ID.")
    parts.append("Human approval required before any refund.")
    return " ".join(parts)
