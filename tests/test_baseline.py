"""A5 portable expectations, drift classification and safe CLI behavior."""

import json
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from opencs import __version__, baseline, replay
from opencs.check import main
from opencs.examples.billing import resource
from opencs.examples.billing_checks import Row
from opencs.examples.billing_events import inspect_events
from opencs.examples.billing_import import InvalidCase


def entry(key: int, sample: str = "two-turns") -> Row:
    return {
        "case_id": f"CS-{key:03}",
        "review": inspect_events(
            replay.examples()[sample], resource("policy.json"), resource("scenario.json")
        ),
    }


def reviewed() -> Row:
    items = [
        entry(1),
        entry(2, "note-503"),
        entry(3, "note-503"),
        entry(4, "wrong-team"),
        entry(5, "team-timeout"),
        entry(6, "first-service"),
    ]
    base = baseline.snapshot(baseline.compare(items))
    for i in (2, 3):
        base["cases"][i]["expected"] = deepcopy(base["cases"][i]["observed"])
    return base


def changed() -> list[Row]:
    return [
        entry(4),
        entry(5, "team-timeout"),
        entry(2),
        entry(1, "note-503"),
        entry(3, "note-503"),
        entry(7),
    ]


def test_reordered_batches_missing_new_and_unexpected_pass() -> None:
    result = baseline.compare(changed(), reviewed())
    assert not result["passed"]
    assert result["total"] == 7 and result["matched"] == 2
    assert {row["case_id"]: row["status"] for row in result["cases"]} == {
        "CS-001": "new_failure",
        "CS-002": "fixed",
        "CS-003": "expected_failure",
        "CS-004": "unexpected_pass",
        "CS-005": "persistent",
        "CS-006": "missing",
        "CS-007": "added",
    }
    with pytest.raises(InvalidCase):
        baseline.snapshot(result)


@pytest.mark.parametrize(
    "change", ["duplicate", "code", "evidence", "stage", "leak", "bad-key", "empty"]
)
def test_unreviewed_baseline_fields_are_rejected(change: str) -> None:
    doc = reviewed()
    point = doc["cases"][2]["expected"]["issues"][0]
    if change == "duplicate":
        doc["cases"].append(doc["cases"][0])
    elif change == "code":
        point["code"] = "invented"
    elif change == "evidence":
        point["evidence_refs"].append("raw-value")
    elif change == "stage":
        point["stage"] = "private"
    elif change == "leak":
        doc["sensitive"] = "not a baseline"
    elif change == "bad-key":
        doc["cases"][0]["case_id"] = "name@example.invalid"
    else:
        doc["cases"] = []
    with pytest.raises(InvalidCase):
        baseline.validate(doc)


@pytest.mark.parametrize("drift", ["reference", "reason", "human", "duplicate"])
def test_matching_codes_alone_cannot_pass(drift: str) -> None:
    items = [entry(1, "wrong-team"), entry(2, "first-service")]
    base = deepcopy(baseline.snapshot(baseline.compare(items), accept_current=True))
    if drift == "reference":
        items[0]["review"]["issues"][0]["occurrences"][0]["evidence_refs"].pop()
    elif drift == "reason":
        items[0] = entry(1, "note-503")
    elif drift == "human":
        items[1] = entry(2)
    else:
        items.append(items[0])
    result = baseline.compare(items, base)
    assert not result["passed"]
    assert ("invalid" if drift == "duplicate" else "new_failure") in result["counts"]


def test_cli_gates_expectations_and_preserves_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(*args: str | Path) -> int:
        monkeypatch.setattr(sys, "argv", ["check", *map(str, args)])
        return main()

    first, second = tmp_path / "private-1.json", tmp_path / "private-2.json"
    base, report = tmp_path / "baseline.json", tmp_path / "comparison.json"
    one, two = entry_case("wrong-team", 1), entry_case("first-service", 2)
    first.write_text(json.dumps(one))
    second.write_text(json.dumps(two))
    assert run("--batch", first, second, "--save-baseline", base, "--accept-current") == 1
    original = base.read_text()
    assert run("--batch", second, first, "--baseline", base, "--output", report) == 0
    result = json.loads(report.read_text())
    assert not result["offline_passed"] and result["comparison"]["passed"]
    assert "private-" not in report.read_text() + original
    first.write_text(json.dumps(entry_case("mapped", 1)))
    assert run("--batch", first, second, "--baseline", base, "--output", report) == 1
    assert json.loads(report.read_text())["comparison"]["cases"][0]["status"] == "unexpected_pass"
    assert run("--batch", first, first, "--baseline", base) == 2
    second.write_text("{")
    assert run("--batch", first, second, "--baseline", base) == 2
    for args in [
        ("--baseline", base, "--output", base),
        ("--save-baseline", base),
        ("--baseline", second),
    ]:
        with pytest.raises(SystemExit) as exc:
            run("--batch", first, *args)
        assert exc.value.code == 2
    assert base.read_text() == original


def entry_case(name: str, n: int) -> Row:
    return {**replay.examples()[name], "case_id": f"CS-{n:03}"}


def browser_comparison(script: str, entries: list[Row], base: Row, name: str = "") -> list[Any]:
    if not shutil.which("node"):
        pytest.skip("Node 22 required for viewer comparisons")
    setup = """
    const {rules, version, entries, baseline, name} =
        JSON.parse(require("node:fs").readFileSync(0,"utf8"));
    const b=require("./compare.js")(rules, version);
    """
    args: dict[str, Any] = {
        "rules": replay.rules(),
        "version": __version__,
        "entries": entries,
        "baseline": base,
        "name": name,
    }
    node = subprocess.run(
        ["node", "-e", setup + script],
        capture_output=True,
        text=True,
        check=True,
        input=json.dumps(args),
        cwd=Path(__file__).resolve().parents[1] / "opencs/replay_web",
    )
    result: list[Any] = json.loads(node.stdout)
    return result


def test_node_matches_python_baseline_and_anonymous_file_key() -> None:
    script = """
    const result=b.compare(entries,baseline);
    const saved=b.snapshot(b.compare(entries));
    b.fileKey(name).then(key=>process.stdout.write(JSON.stringify([key,result,saved])));
    """
    name = "e\u0301-脱敏.json"
    entries = changed()
    assert browser_comparison(script, entries, reviewed(), name) == [
        baseline.file_key(name),
        baseline.compare(entries, reviewed()),
        baseline.snapshot(baseline.compare(entries)),
    ]


def test_manual_expectations_leave_regressions_and_real_fixes_intact() -> None:
    base = baseline.snapshot(baseline.compare([entry(1), entry(2, "wrong-team")]))
    entries = [entry(1, "wrong-team"), entry(2)]
    original = baseline.compare(entries, base)
    script = """
    const [one,two] = b.compare(entries,baseline).cases;
    const edits = new Map([[one.case_id, one.actual], [two.case_id, two.expected]]);
    const report = b.compare(entries,baseline,edits);
    const saved = b.snapshot(report);
    edits.delete(one.case_id);
    process.stdout.write(JSON.stringify([report,saved,b.compare(entries,baseline,edits)]));
    """
    report, saved, reset = browser_comparison(script, entries, base)
    assert report.pop("current") == {"adjusted": 1, "matched": 2, "passed": True}
    assert report["cases"][0].pop("adjustment") == {
        "expected": original["cases"][0]["actual"],
        "matches": True,
    }
    assert report == original == reset
    assert report["counts"] == {"new_failure": 1, "fixed": 1}
    assert saved == baseline.snapshot(original, accept_current=True)
    assert baseline.compare(entries, saved)["counts"] == {"expected_failure": 1, "passed": 1}


def test_browser_edits_distinguish_evidence_drift_added_and_invalid_cases() -> None:
    entries = [entry(1, "wrong-team"), entry(2), entry(2), entry(7)]
    initial = baseline.compare([entry(1, "wrong-team"), entry(3)])
    base = baseline.snapshot(initial, accept_current=True)
    entries[0]["review"]["issues"][0]["occurrences"][0]["evidence_refs"].pop()
    script = """
    const [one,duplicate,,added,missing] = b.compare(entries,baseline).cases;
    const pass = {state:"not_verified", issues:[]};
    const edits = new Map([[one.case_id,one.actual], [duplicate.case_id,pass],
      [added.case_id,pass], [missing.case_id,pass]]);
    const report = b.compare(entries,baseline,edits);
    edits.set(one.case_id,pass);
    process.stdout.write(JSON.stringify([report,b.compare(entries,baseline,edits)]));
    """
    report, mismatch = browser_comparison(script, entries, base)
    assert report.pop("current") == {"adjusted": 2, "matched": 2, "passed": False}
    for index in (0, 3):
        assert report["cases"][index].pop("adjustment")["matches"]
    assert report == baseline.compare(entries, base)
    assert mismatch["current"]["matched"] == 1
    assert not mismatch["cases"][0]["adjustment"]["matches"]
