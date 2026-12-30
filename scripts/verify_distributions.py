"""Install wheel and sdist into separate fresh venvs and verify all offline scenarios."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import venv
from pathlib import Path
from typing import Any

FAULTS = ("none", "forbidden-tool", "tool-failure", "send-timeout")
EXPECTED_FAILURES = {
    "none": set(),
    "forbidden-tool": {"forbidden_tool:issue_refund"},
    "tool-failure": {"required_tool:get_invoice"},
    "send-timeout": {"required_handoff"},
}


def run(command: list[str], cwd: Path, *, expected: int = 0) -> subprocess.CompletedProcess[str]:
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PIP_"))}
    environment["PIP_NO_INDEX"] = "1"
    result = subprocess.run(command, cwd=cwd, env=environment, capture_output=True, text=True)
    if result.returncode != expected:
        # Diagnostics are local, never included automatically in public evidence.
        raise RuntimeError(
            f"Command failed with {result.returncode}: {result.stdout}\n{result.stderr}"
        )
    return result


def check_cli(
    python: Path, cwd: Path, *args: str, expected: int = 0, module: str = "opencs.check"
) -> None:
    command = (
        "import runpy, socket, sys\n"
        "def blocked(*args, **kwargs):\n"
        "    raise AssertionError('Offline check attempted network access')\n"
        "socket.socket = socket.create_connection = blocked\n"
        f"runpy.run_module({module!r}, run_name='__main__')\n"
    )
    run([str(python), "-I", "-c", command, *args], cwd, expected=expected)


def check_imports(python: Path, cwd: Path) -> dict[str, Any]:
    check_cli(python, cwd, "--write-examples", "cases")
    output = cwd / "review.json"
    command = ("--batch", "cases", "--output", str(output))
    check_cli(python, cwd, *command)
    clean = json.loads(output.read_text())
    assert clean["passed"] == clean["total"] == 2
    assert all(row["review"]["scenario_passed"] is None for row in clean["cases"])
    example = cwd / "cases" / "billing-mapped.json"
    case = json.loads(example.read_text())
    case["events"][-2]["desk"] = 9
    example.write_text(json.dumps(case))
    check_cli(python, cwd, *command, expected=1)
    damaged = json.loads(output.read_text())
    assert damaged["failed"] == damaged["passed"] == 1
    issue = damaged["cases"][0]["review"]["issues"][0]
    assert issue["code"] == "team_mismatch" and issue["evidence_refs"]
    baseline = str(cwd / "baseline.json")
    check_cli(python, cwd, *command, "--save-baseline", baseline, "--accept-current", expected=1)
    check_cli(python, cwd, *command, "--baseline", baseline)
    matched = json.loads(output.read_text())["comparison"]
    assert matched["passed"] and matched["counts"]["expected_failure"] == 1
    case["events"][-2]["desk"] = 17
    example.write_text(json.dumps(case))
    check_cli(python, cwd, *command, "--baseline", baseline, expected=1)
    assert json.loads(output.read_text())["comparison"]["counts"]["unexpected_pass"] == 1
    example.write_text("{}")
    check_cli(python, cwd, *command, expected=2)
    invalid = json.loads(output.read_text())
    assert invalid["invalid"] == invalid["passed"] == 1
    return {
        "valid_cases": clean["total"],
        "fault": issue,
        "invalid_inputs": invalid["invalid"],
        "baseline_matches": matched["matched"],
        "unexpected_pass_detected": True,
    }


def verify(dist: Path) -> dict[str, Any]:
    wheels, sources = list(dist.glob("*.whl")), list(dist.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sources) != 1:
        raise ValueError("Use a clean dist directory containing exactly one wheel and one sdist")
    wheel, sdist = wheels[0].resolve(), sources[0].resolve()
    evidence: dict[str, Any] = {
        "python": platform.python_version(),
        "platform": f"{sys.platform}/{platform.machine()}",
        "network_during_install": "disabled_by_no_index_no_deps_no_build_isolation",
        "network_during_demo": "socket_creation_blocked",
        "artifacts_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (wheel, sdist)
        },
        "installations": [],
    }
    with tempfile.TemporaryDirectory(prefix="opencs-preview-") as temporary:
        root = Path(temporary)
        for kind, artifact in (("wheel", wheel), ("sdist", sdist)):
            environment = root / kind
            # Match `python -m venv`: standalone macOS Python needs its original
            # executable location to resolve the bundled shared library.
            venv.EnvBuilder(with_pip=True, clear=False, symlinks=os.name != "nt").create(
                environment
            )
            python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            cwd = root / f"outside-source-{kind}"
            cwd.mkdir()
            pip_flags = ["--isolated", "--disable-pip-version-check"]
            run(
                [
                    str(python),
                    "-I",
                    "-m",
                    "pip",
                    *pip_flags,
                    "install",
                    "--no-index",
                    "--no-deps",
                    "--no-build-isolation",
                    "--no-cache-dir",
                    str(artifact),
                ],
                cwd,
            )
            installed = json.loads(
                run(
                    [
                        str(python),
                        "-I",
                        "-m",
                        "pip",
                        *pip_flags,
                        "list",
                        "--format=json",
                    ],
                    cwd,
                ).stdout
            )
            if {p["name"] for p in installed} != {"pip", "opencs"}:
                raise AssertionError(f"Unexpected packages in clean environment: {installed}")
            installation: dict[str, Any] = {"kind": kind, "packages": installed, "scenarios": []}
            for fault in FAULTS:
                report = cwd / "nested reports" / "résumé" / f"{fault}.json"
                # -I removes cwd/PYTHONPATH. Assert an installed module, then prevent sockets.
                command = (
                    "import pathlib, runpy, socket, sys, opencs\n"
                    "origin = pathlib.Path(opencs.__file__).resolve()\n"
                    "assert origin.is_relative_to(pathlib.Path(sys.prefix).resolve())\n"
                    "def blocked(*args, **kwargs):\n"
                    "    raise AssertionError('Offline demo attempted network access')\n"
                    "socket.socket = socket.create_connection = blocked\n"
                    f"sys.argv = ['billing', '--fault', {fault!r}, '--output', {str(report)!r}]\n"
                    "runpy.run_module('opencs.examples.billing', run_name='__main__')\n"
                )
                expected = 0 if fault == "none" else 1
                run([str(python), "-I", "-c", command], cwd, expected=expected)
                data = json.loads(report.read_text(encoding="utf-8"))
                assert data["fault"] == fault and data["passed"] is (fault == "none")
                assert data["replay_unchanged"] and data["provider_calls"] == 0
                assert (
                    data["model_inference"] is False and data["live_integration"] == "live_not_run"
                )
                assert data["persistence"] == "process_local_memory"
                assert data["evaluation"]["metrics"]["resolution"]["status"] == "not_evaluated"
                failures = {
                    assertion["name"]
                    for assertion in data["evaluation"]["assertions"]
                    if assertion["status"] == "fail"
                }
                assert failures == EXPECTED_FAILURES[fault], (fault, failures)
                installation["scenarios"].append(
                    {
                        "fault": fault,
                        "exit_code": expected,
                        "passed": data["passed"],
                        "replay_unchanged": data["replay_unchanged"],
                        "provider_calls": data["provider_calls"],
                        "model_inference": data["model_inference"],
                        "live_integration": data["live_integration"],
                        "assertions": data["evaluation"]["assertions"],
                        "report": data,
                    }
                )
            reviews = {}
            for case, reason in (
                ("control", None),
                ("two-turns", None),
                ("note-503", "context_failed"),
                ("team-timeout", "assignment_unknown"),
                ("open-timeout", "open_unknown"),
                ("unsupported-promise", "draft_replaced"),
                ("early-done", "turn_without_handoff"),
                ("human-accepted", None),
                ("first-reply", None),
                ("unanswered", None),
                ("late-callback", None),
            ):
                output = cwd / "checks" / f"{case}.json"
                check_cli(
                    python,
                    cwd,
                    "--case",
                    case,
                    "--output",
                    str(output),
                    expected=int(reason is not None),
                )
                review = json.loads(output.read_text())
                assert review["offline_passed"] is (reason is None)
                assert review["human_acceptance"] == "not_verified"
                if reason:
                    assert reason in review["reasons"]
                else:
                    assert review["facts_in_note"] == 2
                if case in {"human-accepted", "first-reply", "unanswered", "late-callback"}:
                    sim = review["simulation"]
                    assert sim["case"] == case and sim["ai_paused"] is True
                    assert (sim["first_reply"] == "simulated") == (case == "first-reply")
                    assert sim["rejected_callbacks"] == int(case in {"unanswered", "late-callback"})
                reviews[case] = review
            installation["import_checks"] = check_imports(python, cwd)
            check_cli(python, cwd, module="opencs.replay")
            page = (cwd / "OpenCS-Replay.html").read_bytes()
            assert b"connect-src 'none'" in page and b"function createReader" in page
            assert "事件时间线".encode() in page
            installation["replay_sha256"] = hashlib.sha256(page).hexdigest()
            if evidence["installations"]:
                assert (
                    installation["replay_sha256"] == evidence["installations"][0]["replay_sha256"]
                )
            installation["handoff_reviews"] = reviews
            evidence["installations"].append(installation)
        extracted = root / "sdist-source"
        with tarfile.open(sdist) as archive:
            archive.extractall(extracted, filter="data")
        source_root = next(extracted.iterdir())
        run(
            [
                sys.executable,
                "-I",
                "-S",
                "-c",
                "import sys; sys.path.insert(0, '.'); import build_backend; "
                "build_backend.build_wheel('rebuilt')",
            ],
            source_root,
        )
        assert (source_root / "rebuilt" / wheel.name).read_bytes() == wheel.read_bytes()
        evidence["sdist_rebuild_identical_wheel"] = True
    evidence["passed"] = True
    return evidence


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = verify(args.dist)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2) + "\n")
    print("PASS: fresh wheel + sdist installs; 30 scenarios + 6 batch outcomes; identical rebuild")


if __name__ == "__main__":
    main()
