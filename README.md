# OpenCS

**Test the handoff from an AI assistant to a human support team.**

OpenCS is an open-source Python runtime for teams that connect their own AI agents and business APIs to a support inbox. Replay a billing dispute locally. See which tools ran, what reached the private note, and exactly where delivery stopped.

[Watch the 30-second demo (MP4)](docs/media/opencs.mp4) · [Read a trace](docs/guide.md) · [Roadmap](docs/roadmap.md) · [Apache 2.0](LICENSE)

![AgentBot handoff from invoice lookup through private note, team assignment and opening the conversation. Stop on uncertain delivery and verify human acceptance separately.](docs/media/handoff.svg)

## Run a case

From this source checkout, use Python 3.12 or 3.13. The runtime uses the standard library. No test account, model key, Docker or network connection is needed.

```sh
python -m opencs.check
```

A customer reports a duplicate charge and asks for a human on the next turn. The demo uses the real OpenCS runtime with scripted model, tool and Chatwoot responses.

```text
OpenCS   /   Offline billing review   /   PASS
Request            requested
Facts in note      2 of 2
Private note       sent
Team assignment    sent
Open conversation  sent
Human acceptance   not_verified
Resolution         pending_human
```

**PASS covers the offline checks.** The example has two query results, a private note and three simulated delivery receipts. A person still has to accept the case. Only an external human process can approve and execute a refund.

## Break the handoff

```sh
python -m opencs.check --case team-timeout --output review.json
```

The command intentionally exits **1**. The note was sent, the team assignment is unknown, and opening the conversation was skipped. Check the provider state before retrying. A recorded request can pass the original scenario check while the delivery check fails.

| Case | What to look for | Exit |
| --- | --- | --- |
| `control` | Single-turn handoff with all receipts | 0 |
| `two-turns` | Two scoped facts survive the follow-up message | 0 |
| `note-503` | A failed private note stops assignment | 1 |
| `team-timeout` | Assignment is uncertain and no later step runs | 1 |
| `open-timeout` | The queue state needs confirmation | 1 |
| `unsupported-promise` | The approved billing reply replaces a false refund claim and flags the draft | 1 |
| `early-done` | The agent ends its turn before any investigation or handoff | 1 |

## Inspect the evidence

```sh
python -m opencs.examples.billing --case two-turns --output trace.json
python -m opencs.check --input trace.json --output review.json
```

The full trace includes synthetic messages, tool responses and evidence references. The compact review omits those payloads. Keep full traces private. The [audit walkthrough](docs/guide.md) explains how to follow a reference and how to reproduce the original tool and reply faults.

## Scope

This checkout is the **0.1.0a2 offline development candidate**. The [previous prerelease](https://github.com/Sealdot/opencs/releases/tag/v0.1.0a1) predates `opencs.check`. Use this checkout or build its wheel for the commands above.

- The runtime enforces tool permissions before execution, pauses public AI replies on a handoff request and records actions within a tenant and conversation.
- The billing example restricts public text and selects facts for one dispute. Other applications supply their own policies. [Integration boundaries](docs/guide.md#integration-boundaries)
- All state is in memory. Restarts lose deduplication, pause state and evidence. Live Chatwoot delivery, actual human acceptance, model quality, durable recovery and voice remain unverified. **Do not route production traffic to this preview.**

[Documentation](docs/README.md) · [Build and test](docs/guide.md#build-and-test) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
