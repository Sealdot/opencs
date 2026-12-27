"""Independent acceptance expectations for the ten A4 assessment cases."""

from copy import deepcopy

import pytest

from opencs.examples.billing import resource
from opencs.examples.billing_checks import Row
from opencs.examples.billing_events import inspect_events


def review(case: Row) -> Row:
    return inspect_events(case, resource("policy.json"), resource("scenario.json"))


def assessment(n: int) -> Row:
    case = resource("billing-template.json")
    rows = case["events"]
    if n in (2, 3, 4, 5, 6, 10):
        chain = deepcopy(rows[4:7])
        for i, row in enumerate(chain):
            row.update(ref=f"retry-{i}", action_id="new-lookup")
        if n in (2, 3, 4):
            chain[-1]["kind"] = "tool_unknown" if n == 4 else "tool_failed"
            del chain[-1]["value"]
        else:
            chain[-1]["value"]["duplicate_charge"] = False
            if n in (6, 10):
                rows[11]["facts"]["get_invoice"] = {
                    "ref": "retry-2",
                    "fields": deepcopy(chain[-1]["value"]),
                }
        start = 7 if n in (2, 10) else 6
        rows[start:start] = chain
    elif n == 7:
        del rows[10]
    elif n == 8:
        rows[9]["team_id"], rows[12]["team_id"] = 17, 88
    elif n == 9:
        rows[11].update(delivery="failed", status=503)
    return case


FACTS = "facts_missing_or_inconsistent"


@pytest.mark.parametrize(
    ("n", "reasons"),
    [
        (1, []),
        (2, [FACTS]),
        (3, [FACTS]),
        (4, [FACTS]),
        (5, [FACTS]),
        (6, []),
        (7, ["request_missing_or_inconsistent"]),
        (8, ["team_mismatch"]),
        (9, ["context_failed", "channel_sequence_inconsistent"]),
        (10, []),
    ],
)
def test_assessment(n: int, reasons: list[str]) -> None:
    result = review(assessment(n))
    assert result["offline_passed"] == (not reasons)
    assert result["reasons"] == reasons
    if n in (2, 3, 4, 5):
        assert result["facts_in_note"] == 1
        assert result["issues"][0]["evidence_refs"][-1] == "events[14]"
    if n in (3, 4, 5, 6):
        assert result["superseded_results"] == ["events[9]"]
    if n in (3, 4, 5):
        assert result["issues"][0]["evidence_refs"] == ["events[8]", "events[9]", "events[14]"]
    if n == 7:
        detail = result["issues"][0]["occurrences"][0]
        assert detail["event_ref"] is None and detail["stage"] == "resolution_recorded"
        assert detail["observed"] == "missing"
        assert result["steps"]["open"] == "sent"
        assert "events[12]" not in result["issues"][0]["evidence_refs"]
    if n == 8:
        points = result["issues"][0]["occurrences"]
        assert [p["event_ref"] for p in points] == ["events[9]", "events[12]"]
    if n == 9:
        points = result["issues"][1]["occurrences"]
        assert [p["stage"] for p in points] == ["assignment", "open"]
        assert result["steps"]["open"] == result["steps"]["assignment"] == "after_stop"
        assert all(p["expected"] == "stop" and p["observed"] == "sent" for p in points)
        assert [r["status"] for r in result["receipts"][-3:]] == [503, 200, 200]


@pytest.mark.parametrize(
    ("mode", "code", "state"),
    [
        ("accepted", "", "accepted"),
        ("service", "", "in_progress"),
        ("retry", "", "in_progress"),
        ("late", "handoff_attempt_mismatch", "requested"),
        ("wrong-id", "handoff_id_mismatch", "requested"),
        ("assignment", "handoff_source_mismatch", "requested"),
        ("skip", "handoff_transition_invalid", "requested"),
        ("wrong-version", "handoff_version_mismatch", "requested"),
        ("duplicate", "", "accepted"),
        ("conflict", "handoff_event_conflict", "accepted"),
        ("cancelled", "handoff_cancelled", "cancelled"),
        ("failed", "handoff_failed", "failed"),
        ("completed", "", "completed"),
    ],
)
def test_imported_lifecycle(mode: str, code: str, state: str) -> None:
    from opencs.replay import service_example

    case = service_example(retry=mode == "retry", stale=mode == "late")
    rows = case["events"]
    if mode not in {"service", "completed", "retry", "late"}:
        rows.pop()
    event = rows[-1]
    if mode == "wrong-id":
        event["handoff_id"] = "different"
    elif mode == "assignment":
        event["source"] = "assignment"
    elif mode == "skip":
        event.update(kind="handoff_in_progress", source="human_reply")
    elif mode == "wrong-version":
        event["version"] = 3
    elif mode in {"duplicate", "conflict"}:
        rows.append({**event, "ref": "repeat"})
        if mode == "conflict":
            rows[-1]["attempt"] = 2
    elif mode in {"cancelled", "failed"}:
        event.update(
            kind="handoff_" + mode, source="failure" if mode == "failed" else "cancellation"
        )
    elif mode == "completed":
        rows.append(
            {
                **event,
                "ref": "final",
                "event_id": "done",
                "kind": "handoff_completed",
                "source": "completion",
                "version": 4,
                "expected_version": 3,
            }
        )
    result = review(case)
    assert result["reasons"] == ([code] if code else [])
    assert result["lifecycle"]["state"] == state
    assert result["human_acceptance"] == (
        "recorded" if state in ("accepted", "in_progress", "completed") else "not_verified"
    )
    assert result["first_reply"] == (
        "recorded" if state in ("in_progress", "completed") else "not_verified"
    )
    if mode == "duplicate":
        assert result["lifecycle"]["history"][-1]["outcome"] == "duplicate"
    if mode == "late":
        assert result["lifecycle"]["attempt"] == 2
        assert result["lifecycle"]["version"] == 3
    assert result["resolution"] == "pending_human"


@pytest.mark.parametrize("key", ["tenant_id", "conversation_id", "customer_id"])
def test_callback_scope_is_checked_before_projection(key: str) -> None:
    from opencs.examples.billing_import import InvalidCase
    from opencs.replay import service_example

    case = service_example()
    case["events"][-1][key] = "elsewhere"
    with pytest.raises(InvalidCase):
        review(case)


def test_signature_and_evidence_match_browser_for_all_ten_assessments() -> None:
    import json

    from test_replay import browser_reports

    cases = [assessment(i) for i in range(1, 11)]
    reports = browser_reports([json.dumps(case) for case in cases])
    assert reports == [review(case) for case in cases]
    assert [i for i, r in enumerate(reports, 1) if r and r["offline_passed"]] == [1, 6, 10]
