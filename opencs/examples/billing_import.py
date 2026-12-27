"""Read de-identified billing event lists. No file-supplied code or network lookups."""

from __future__ import annotations

import re
from datetime import datetime

from opencs.domain.validation import json_value

from .billing_checks import Row
from .billing_lifecycle import CALLBACKS

FORMAT = "opencs.billing.v1"
MINIMUM = {"plan", "duplicate_charge"}
FIELDS = MINIMUM | {"amount", "invoice_id"}
_BASE = {"tenant_id", "conversation_id", "event_id", "kind", "ref"}
_CALL = {"name", "action_id"}
_RECEIPT = {"target", "delivery", "action_id"}
_LIFECYCLE = {"customer_id", "handoff_id", "source", "version", "expected_version", "attempt"}
_COLUMNS = {
    **dict.fromkeys(CALLBACKS, _LIFECYCLE),
    "event_received": {"customer_id", "occurred_at", "intent"},
    "tool_attempt": _CALL | {"arguments"},
    "tool_prepared": _CALL | {"authorized"},
    "tool_succeeded": _CALL | {"value"},
    "tool_failed": _CALL,
    "tool_unknown": _CALL,
    "tool_denied": _CALL,
    "reply": _RECEIPT | {"template_id", "draft_replaced"},
    "handoff_requested": {"action_id", "team_id", "reason"},
    "resolution_recorded": {"resolution"},
    "context": _RECEIPT | {"private", "facts"},
    "assignment": _RECEIPT | {"team_id"},
    "open": _RECEIPT | {"state"},
}


class InvalidCase(ValueError):
    """Only static labels, verified anonymous case numbers and integer offsets may be shown."""

    case_id: str | None = None


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise InvalidCase(message)


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _mapping(mapping: Row, name: str, targets: set[str]) -> dict[str, str]:
    aliases = mapping.get(name, {})
    _require(
        isinstance(aliases, dict)
        and all(
            _text(k) and _text(v) and v in targets and (k not in targets or k == v)
            for k, v in aliases.items()
        )
        and len(set(aliases.values())) == len(aliases),
        "Invalid or ambiguous mapping",
    )
    return dict(aliases)


def _scalars(values: Row, where: str) -> None:
    for key, value in values.items():
        if key in {"stale", "expired", "duplicate_charge"}:
            valid = type(value) is bool
        elif key == "amount":
            valid = type(value) in (float, int)
        else:
            valid = _text(value)
        _require(valid, where + " invalid value type for " + key)


def _validate_payload(kind: str, data: Row, where: str) -> None:
    keys = _COLUMNS[kind]
    optional = {"status"} if "delivery" in keys else set()
    if kind in CALLBACKS:
        optional = {"occurred_at"}
    _require(keys <= data.keys() <= keys | optional, where + " check event columns")
    for key in keys - {
        "version",
        "attempt",
        "expected_version",
        "authorized",
        "arguments",
        "value",
        "facts",
        "team_id",
        "private",
        "draft_replaced",
    }:
        _require(_text(data[key]), where + " expected text for " + key)
    for key in keys & {"private", "draft_replaced", "authorized"}:
        _require(type(data[key]) is bool, where + " expected boolean for " + key)
    if kind in CALLBACKS:
        for key in ("attempt", "version", "expected_version"):
            _require(
                type(data[key]) is int and 0 < data[key] <= 9007199254740991,
                where + " invalid " + key,
            )
        if "occurred_at" in data:
            try:
                stamp = datetime.fromisoformat(data["occurred_at"])
            except (ValueError, TypeError):
                raise InvalidCase(where + " invalid callback time") from None
            _require(stamp.tzinfo is not None, where + " callback timezone required")
    if "team_id" in keys:
        _require(type(data["team_id"]) is int and data["team_id"] > 0, where + " invalid team_id")
    if "delivery" in keys:
        _require(data["delivery"] in ("sent", "failed", "unknown"), where + " invalid delivery")
        if "status" in data:
            _require(
                type(data["status"]) is int and 100 <= data["status"] <= 599,
                where + " invalid status",
            )
    allowed_ids = {"customer_id", "invoice_id"}
    if kind == "tool_attempt":
        _require(
            isinstance(data["arguments"], dict) and data["arguments"].keys() <= allowed_ids,
            where + " unexpected tool arguments",
        )
        _scalars(data["arguments"], where)
    if kind == "tool_succeeded":
        allowed = FIELDS | allowed_ids | {"expired", "stale", "expires_at"}
        _require(
            isinstance(data["value"], dict) and data["value"].keys() <= allowed,
            where + " unexpected tool fields",
        )
        _scalars(data["value"], where)
    if kind == "context":
        facts = data["facts"]
        _require(
            isinstance(facts, dict) and set(facts) <= {"get_customer", "get_invoice"},
            where + " invalid facts",
        )
        for fact in facts.values():
            _require(
                isinstance(fact, dict)
                and set(fact) == {"ref", "fields"}
                and _text(fact["ref"])
                and isinstance(fact["fields"], dict)
                and fact["fields"].keys() <= FIELDS,
                where + " invalid fact reference or fields",
            )


def read_events(case: Row) -> list[Row]:
    """Normalize column aliases, enforcing the scope on every row before projecting facts."""
    json_value(case)
    required = {"format", "scope", "expect", "events"}
    _require(
        required <= case.keys() <= required | {"mapping", "replay_unchanged", "case_id"}
        and case["format"] == FORMAT,
        "Expected opencs.billing.v1",
    )
    _require(
        "replay_unchanged" not in case or type(case["replay_unchanged"]) is bool,
        "Invalid replay observation",
    )
    if "case_id" in case:
        _require(
            isinstance(case["case_id"], str)
            and re.fullmatch(r"CS-[0-9]{3,8}", case["case_id"]) is not None,
            "Expected an anonymous CS-001 case number",
        )
    scope = case["scope"]
    _require(
        isinstance(scope, dict)
        and set(scope) == {"tenant_id", "conversation_id", "customer_id"}
        and all(_text(v) for v in scope.values()),
        "Invalid case scope",
    )
    expect = case["expect"]
    _require(
        isinstance(expect, dict)
        and set(expect)
        == {"mode", "external_conversation_id", "team_id", "reply_template", "required_fields"}
        and expect["mode"] in ("assignment", "agent_bot")
        and type(expect["team_id"]) is int
        and expect["team_id"] > 0
        and _text(expect["external_conversation_id"])
        and _text(expect["reply_template"]),
        "Invalid case expectations",
    )
    fields = expect["required_fields"]
    _require(
        isinstance(fields, list)
        and all(_text(f) for f in fields)
        and len(fields) == len(set(fields))
        and MINIMUM <= set(fields) <= FIELDS,
        "Invalid required_fields",
    )
    mapping = case.get("mapping", {})
    _require(
        isinstance(mapping, dict) and set(mapping) <= {"columns", "kinds"}, "Invalid field mapping"
    )
    columns = _mapping(mapping, "columns", _BASE.union({"status"}, *_COLUMNS.values()))
    kinds = _mapping(mapping, "kinds", set(_COLUMNS))
    _require(
        isinstance(case["events"], list) and bool(case["events"]), "Expected an ordered event list"
    )
    rows = []
    refs: set[str] = set()
    turns: set[str] = set()
    at = None
    for i, event in enumerate(case["events"]):
        where = f"events[{i}]"
        _require(isinstance(event, dict), where + " expected an object")
        data = {columns.get(k, k): v for k, v in event.items()}
        _require(
            len(data) == len(event) and all(_text(data.get(k)) for k in _BASE),
            where + " ambiguous or missing identity",
        )
        _require(
            all(data[k] == scope[k] for k in ("tenant_id", "conversation_id")),
            where + " mixed scope",
        )
        raw_kind = data.pop("kind")
        kind = kinds.get(raw_kind, raw_kind)
        _require(kind in _COLUMNS, where + " unknown kind")
        ref = data.pop("ref")
        _require(ref not in refs, where + " duplicate reference")
        refs.add(ref)
        del data["tenant_id"], data["conversation_id"]
        turn = data.pop("event_id")
        _validate_payload(kind, data, where)
        if kind in CALLBACKS:
            _require(data["customer_id"] == scope["customer_id"], where + " customer mismatch")
        if kind == "event_received":
            _require(
                data["customer_id"] == scope["customer_id"] and turn not in turns,
                where + " customer or turn mismatch",
            )
            turns.add(turn)
            try:
                stamp = datetime.fromisoformat(data["occurred_at"])
            except ValueError:
                raise InvalidCase(where + " invalid event time") from None
            _require(
                stamp.tzinfo is not None and (at is None or stamp >= at),
                where + " invalid turn order or timezone",
            )
            at = stamp
        data["event_id"] = turn
        rows.append({"kind": kind, "data": data, "ref": ref})
    return rows
