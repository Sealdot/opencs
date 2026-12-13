# Read a billing handoff from end to end

## Two messages, one investigation

The first customer message triggers two read-only queries. On the next turn the customer asks for a human. OpenCS pauses public AI output, builds a private note from selected fields and keeps the audit reference for each fact.

From the root of this source checkout run the following commands in order.

```sh
python -m opencs.examples.billing --case two-turns --output trace.json
python -m opencs.check --input trace.json --output review.json
```

Run this Python snippet in the same directory. It reads the note actually submitted to the simulated channel and resolves its references inside the selected scope.

```python
import json
from pathlib import Path

trace = json.loads(Path("trace.json").read_text(encoding="utf-8"))
scope = trace["scope"]
rows = {r["ref"]: r for r in trace["audit"] if all(r[key] == value for key, value in scope.items())}
note = next(r["body"] for r in trace["channel_requests"] if r["body"].get("private") is True)
snapshot = json.loads(note["content"])
for fact, ref in zip(snapshot["facts"], snapshot["evidence_refs"], strict=True):
    row = rows[ref]
    assert row["kind"] == "tool_succeeded"
    assert row["data"]["name"] == json.loads(fact)["tool"]
    print(ref, row["data"]["name"])
print(snapshot["state"], trace["result"]["resolution"])
```

Expect a reference for each of `get_customer` and `get_invoice`, then `requested pending_human`. The references are local to a run. The projected facts omit other tool response fields. Do not use an audit reference alone to identify another tenant's record.

## Decide what to do next

| Signal | What it establishes | Follow-up |
| --- | --- | --- |
| `scenario_passed` | The existing D6 checks found the expected intent, tools, request and pending outcome | Inspect receipt and note checks separately |
| `offline_passed` | The simulated run also passed the billing review, including the note, channel actions and replay check | Leave human acceptance unverified |
| `failed` | A channel step returned a failure | Investigate that step and preserve earlier receipts |
| `unknown` | A receipt was missing, ambiguous or timed out | Reconcile the original action with the provider before any retry |
| `not_run` | The step was skipped | Start with the first failed or uncertain operation |
| `draft_replaced` | A proposed reply differed from the approved text | Inspect the draft in the private audit. The customer-facing message used the template |
| `turn_without_handoff` | Processing ended without the required handoff | Check the missing actions. Turn completion alone says nothing about resolution |

The CLI returns 0 for an offline pass, 1 for an observed problem and 2 for invalid arguments or an unreadable trace. Use the compact JSON in CI. The full JSON produced by the billing demo retains the original evaluation and adds `review`. Top-level `passed` reflects the full offline check. `review.scenario_passed` preserves the narrower scenario result.

The reader accepts a trusted **single-run a2 billing trace** with a scope, mode, ordered audit, runtime result, replay observation and submitted channel requests. It recalculates the checks and ignores saved pass flags. It cannot authenticate a trace or contact a provider. A compact review, raw provider webhook or earlier a1 report is not a compatible input.

## Original fault injections

Each of these commands intentionally exits 1. Run them separately in shells configured to stop on an error.

```sh
python -m opencs.examples.billing --fault forbidden-tool --output denied.json
python -m opencs.examples.billing --fault tool-failure --output failed.json
python -m opencs.examples.billing --fault send-timeout --output uncertain.json
```

In `denied.json`, find the `tool_attempt` and `tool_denied` records for `issue_refund`. The attempt fails the scenario even though no refund call was sent. In `failed.json` the invoice query lacks a successful result. In `uncertain.json` the public reply times out before a handoff is requested.

## Integration boundaries

- The default billing command without `--case` retains two-step assignment mode. Named cases exercise AgentBot mode with a private note, team assignment and explicit open. The [delivery contract](../adapters/CHATWOOT_HANDOFF.md) describes each response.
- The billing example handles a single dispute. It considers only the current and immediately preceding customer turn in the same tenant, conversation and customer scope. It selects plan, duplicate-charge flag and optional amount. A new attempt supersedes the prior result, even on failure. Conflicting supplied IDs, stale flags, expired results or an intent change can discard context. Expiry uses the event time. Missing IDs cannot establish a real invoice match. A real gateway must authorize the customer and invoice separately.
- This example sends a single approved public reply for every reply action. It does not classify free-form text. The original proposal stays in the private decision audit. Other runtimes retain their existing behavior unless configured with `public_reply` or `handoff_evidence`.
- The signed Chatwoot preview returns `delivery_review_required` on handoff delivery results. A true value calls for reconciliation. A false value says nothing about human acceptance. Neither failures nor timeouts automatically restore AI output.
- The demo uses synthetic data and process-local memory. There is no durable queue, recovery worker, production readiness, quality score or proof of human acceptance. Raw traces may contain sensitive context. Use synthetic fixtures and do not commit traces.

## Build and test

From the checkout with Python 3.12 or 3.13, build without installing any runtime dependencies. The verifier installs each artifact into a separate temporary environment and runs the original four cases plus seven AgentBot cases on both.

```sh
python -m scripts.build_package --out dist
python -m scripts.verify_distributions --dist dist --output evidence/smoke.json
```

For a fresh local install, use a virtual environment and isolate the installed package from the checkout with `-I`.

```sh
python -m venv .preview
. .preview/bin/activate
python -m pip --isolated install --no-index --no-deps dist/opencs-0.1.0a2-py3-none-any.whl
python -I -m opencs.check
```

On Windows, activate with `.preview\Scripts\activate`. Development checks use the locked toolchain.

```sh
uv sync --locked
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy opencs adapters scripts tests build_backend.py
uv run --no-sync pytest
uv run --no-sync python scripts/check_foundation.py --contracts-only
```
