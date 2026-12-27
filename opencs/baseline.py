"""Compare reviewed expectations by opaque ID, without storing case payloads or names."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from typing import Any

from opencs import __version__
from opencs.domain.handoff import STATES
from opencs.examples.billing_checks import _ADVICE, Row
from opencs.examples.billing_import import _COLUMNS, InvalidCase

FORMAT = "opencs.baseline.v1"
ID = re.compile(r"(?:CS-[0-9]{3,8}|F-[0-9a-f]{16})")
REF = re.compile(r"(?:(?:events|audit)\[[0-9]{1,10}\]|audit:[0-9]{1,10})")
MATCHES = {"passed", "fixed", "expected_failure"}


def file_key(name: str) -> str:
    """Compatibility fallback for unnumbered v1 files. Never emit the basename."""
    normalized = unicodedata.normalize("NFC", name)
    return "F-" + hashlib.sha256(normalized.encode()).hexdigest()[:16]


def signature(review: Row) -> Row:
    """Preserve every occurrence, without tool values or customer identifiers."""
    issues = []
    for item in review["issues"]:
        for point in item.get("occurrences", [item]):
            issues.append(
                {
                    "code": item["code"],
                    "stage": point.get("stage", "audit"),
                    "at": point.get("event_ref"),
                    "evidence_refs": point["evidence_refs"],
                }
            )
    return {"state": review.get("lifecycle", {}).get("state", "not_verified"), "issues": issues}


def _check(condition: bool) -> None:
    if not condition:
        raise InvalidCase("Invalid baseline. Check the format, case IDs, codes and evidence.")


def _valid_ref(value: object) -> bool:
    return isinstance(value, str) and REF.fullmatch(value) is not None


def _validate_signature(value: Any) -> None:
    _check(isinstance(value, dict) and set(value) == {"state", "issues"})
    _check(
        isinstance(value["state"], str) and value["state"] in STATES | {"not_verified", "missing"}
    )
    _check(isinstance(value["issues"], list))
    for item in value["issues"]:
        _check(isinstance(item, dict) and set(item) == {"code", "stage", "at", "evidence_refs"})
        _check(isinstance(item["code"], str) and item["code"] in _ADVICE)
        _check(isinstance(item["stage"], str) and item["stage"] in (*_COLUMNS, "replay", "audit"))
        _check(item["at"] is None or _valid_ref(item["at"]))
        _check(
            isinstance(item["evidence_refs"], list) and all(map(_valid_ref, item["evidence_refs"]))
        )


def validate(doc: Any) -> dict[str, Row]:
    _check(isinstance(doc, dict) and set(doc) == {"format", "version", "cases"})
    _check(doc["format"] == FORMAT and isinstance(doc["cases"], list) and bool(doc["cases"]))
    _check(
        isinstance(doc["version"], str)
        and re.fullmatch(r"[0-9A-Za-z._-]{1,32}", doc["version"]) is not None
    )
    index: dict[str, Row] = {}
    for case in doc["cases"]:
        _check(isinstance(case, dict) and set(case) == {"case_id", "expected", "observed"})
        key = case["case_id"]
        _check(isinstance(key, str) and ID.fullmatch(key) is not None and key not in index)
        _validate_signature(case["expected"])
        _validate_signature(case["observed"])
        index[key] = case
    return index


def _status(expected: Row, previous: Row | None, actual: Row) -> str:
    if expected == actual:
        if previous is not None and previous != expected:
            return "fixed"
        return "expected_failure" if expected["issues"] else "passed"
    if expected["issues"] and not actual["issues"]:
        return "unexpected_pass"
    if previous is None:
        return "failure"
    return "new_failure" if previous == expected else "persistent"


def compare(cases: list[Row], baseline: Row | None = None) -> Row:
    index = validate(baseline) if baseline is not None else {}
    ids = Counter(case["case_id"] for case in cases)
    results = []
    for case in cases:
        key = case["case_id"]
        last = index.get(key, {})
        previous = last.get("observed")
        actual = signature(case["review"]) if "review" in case else None
        expected = last.get("expected")
        if ids[key] != 1 or actual is None:
            status = "invalid"
        elif baseline is not None and not last:
            status = "added"
        else:
            if expected is None:
                expected = {"state": actual["state"], "issues": []}
            status = _status(expected, previous, actual)
        results.append(
            {
                "case_id": key,
                "status": status,
                "matches": status in MATCHES,
                "expected": expected,
                "previous": previous,
                "actual": actual,
            }
        )
    for key, prior in index.items():
        if key not in ids:
            results.append(
                {
                    "case_id": key,
                    "status": "missing",
                    "matches": False,
                    "expected": prior["expected"],
                    "previous": prior["observed"],
                    "actual": None,
                }
            )
    counts = Counter(row["status"] for row in results)
    matched = sum(row["matches"] for row in results)
    return {
        "version": __version__,
        "baseline_version": baseline["version"] if baseline else None,
        "passed": matched == len(results),
        "matched": matched,
        "total": len(results),
        "counts": dict(counts),
        "cases": results,
    }


def snapshot(comparison: Row, *, accept_current: bool = False) -> Row:
    rows = []
    for row in comparison["cases"]:
        if row["status"] in {"invalid", "missing"}:
            raise InvalidCase("Cannot save a baseline with invalid, duplicate or missing cases")
        actual = row["actual"]
        expected = row["expected"] or {"state": actual["state"], "issues": []}
        rows.append(
            {
                "case_id": row["case_id"],
                "expected": actual if accept_current else expected,
                "observed": actual,
            }
        )
    result = {"format": FORMAT, "version": __version__, "cases": rows}
    validate(result)
    return result
