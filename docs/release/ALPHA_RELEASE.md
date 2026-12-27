# OpenCS 0.1.0a5 — Offline handoff replay and regression checks

Explore a failed handoff without a server. Download [OpenCS-Replay.html](https://github.com/Sealdot/opencs/releases/download/v0.1.0a5/OpenCS-Replay.html) and open it locally in a current Chromium browser. The Chinese interface starts with a synthetic case where an HTTP 200 response hides a wrong-team assignment.

## Changes since v0.1.0a1

- Inspect delivery receipts, evidence from multiple turns and a private handoff summary. Simulate acceptance, first reply, unanswered requests and late callbacks after retry.
- Load de-identified billing cases, map event fields and inspect the timeline. The page processes files in memory and makes no network requests. Remove sensitive information before importing.
- Compare cases by stable ID with portable `opencs.baseline.v1` files in the viewer or CLI. Unexpectedly passing negative controls require review.
- Separate changed expectations from fixes. In the nine-case demo, adopt the current result for CS-001. The original score stays at 6/9 with one fix. The revised expectations match 7/9. Review the changed cases before saving a baseline and export the comparison to keep the original expectations.

## Try the Python checks

Use a clean Python 3.12 or 3.13 virtual environment and the downloaded wheel. The runtime uses the standard library.

```sh
python -m pip --isolated install --no-index --no-deps opencs-0.1.0a5-py3-none-any.whl
python -I -m opencs.check
python -I -m opencs.check --write-examples cases
python -I -m opencs.check --batch cases --save-baseline before.json
python -I -m opencs.check --batch cases --baseline before.json
```

The normal demonstration exits 0 with `pending_human`. The original `forbidden-tool`, `tool-failure` and `send-timeout` injections each exit 1. See the [walkthrough](https://github.com/Sealdot/opencs/blob/v0.1.0a5/docs/guide.md), [viewer guide](https://github.com/Sealdot/opencs/blob/v0.1.0a5/docs/replay.md) and [regression guide](https://github.com/Sealdot/opencs/blob/v0.1.0a5/docs/regression.md).

## Verify the downloads

The six attached files are the standalone viewer, wheel, rebuildable sdist, allowlisted public source archive, `VERIFICATION.json` and `SHA256SUMS`. Download all six to one directory and run `shasum -a 256 -c SHA256SUMS` or `sha256sum -c SHA256SUMS`. The checksums cover the attached files, excluding the checksum list itself. Use the attached public source archive for the exact inventory and `SOURCE_BASELINE.json` hashes. GitHub also generates its own source archives.

The verification record links the tagged commit and CI runs. Each Python version checks both installation formats, expected failures and reproducible wheel builds.

## Preview limits

APIs are unstable. Use synthetic or authorized, pre-redacted inputs only. Imported observations cannot establish a person's identity or a completed refund. State, deduplication and audit are process-local. Restarting loses them. Live Chatwoot, model inference and Voice integrations remain `live_not_run`. Model quality remains `not_evaluated`. Production use, Python 3.14+ validation and PyPI publication are outside this GitHub prerelease.

OpenCS is distributed under [Apache-2.0](https://github.com/Sealdot/opencs/blob/v0.1.0a5/LICENSE). See the [source and license audit](https://github.com/Sealdot/opencs/blob/v0.1.0a5/docs/release/LICENSE_AUDIT.md) for scope and provenance.
