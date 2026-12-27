# OpenCS

**Test the handoff from an AI assistant to a human support team.**

OpenCS is an open-source Python runtime for teams that connect their own AI agents and business APIs to a support inbox. Replay a billing dispute locally. See which tools ran, what reached the private note, and exactly where delivery stopped.

[Import your own case](docs/billing-import.md) · [Watch the 30-second demo (MP4)](docs/media/opencs.mp4) · [Read a trace](docs/guide.md) · [Roadmap](docs/roadmap.md) · [Apache 2.0](LICENSE)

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

## Explore the visual timeline

Download [OpenCS-Replay.html](https://github.com/Sealdot/opencs/releases/download/v0.1.0a5/OpenCS-Replay.html) from the [0.1.0a5 prerelease](https://github.com/Sealdot/opencs/releases/tag/v0.1.0a5) and open it in a current Chromium browser. The standalone Chinese viewer requires no Python installation. To generate the same file from this checkout, use the following command in a writable directory.

```sh
python -m opencs.replay --output OpenCS-Replay.html
```

Open the HTML file locally. The [offline viewer](docs/replay.md) shows where an assignment went to the wrong team despite an HTTP 200 response. Inspect billing and human service examples, map a de-identified export, or compare a batch against reviewed expectations. The page runs without a server.

## Try your own regression suite

```sh
python -m opencs.check --write-examples cases
python -m opencs.check --batch cases --output review.json
```

Start with two synthetic exports. The [import guide](docs/billing-import.md) shows how to map a different team's field names, set an independent target and check the facts submitted in a private note. Change one assignment to see the failing case, the source records and a suggested next action. Files stay local. Use de-identified inputs only.

For CI, exit 0 means all cases passed, 1 signals a failed check, and 2 signals invalid input or a command error. The compact report excludes messages, raw tool values and file names.

Use the [regression guide](docs/regression.md) to save a baseline, flag unexpectedly passing negative controls and distinguish new failures from fixes. In the viewer, editing an expectation changes the current match count. The original baseline still determines regressions and fixes. The [extended event format](docs/billing-import.md#record-human-service-observations) also supports explicit pickup, first reply and retry evidence. The viewer displays recorded observations without authenticating a person.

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

## Simulate human responsibility

```sh
python -m opencs.check --case first-reply
python -m opencs.check --case late-callback
```

| Case | Expected result of the simulation |
| --- | --- |
| `human-accepted` | Explicit synthetic acceptance moves the request to accepted |
| `first-reply` | A separate first service action moves accepted to in progress |
| `unanswered` | Assignment cannot establish acceptance. The request stays pending |
| `late-callback` | After failure and retry, the previous attempt's acceptance is rejected |

All four return 0 when the expected transitions and rejections hold, duplicate callbacks have no new effects and AI remains paused on the next customer message. `human_acceptance` remains `not_verified` throughout. The [walkthrough](docs/guide.md) explains how to read simulation evidence.

## Inspect the evidence

```sh
python -m opencs.examples.billing --case two-turns --output trace.json
python -m opencs.check --input trace.json --output review.json
```

The full trace includes synthetic messages, tool responses and evidence references. The compact review omits those payloads. Keep full traces private. The [audit walkthrough](docs/guide.md) explains how to follow a reference and how to reproduce the original tool and reply faults.

## Scope

This is the **0.1.0a5 offline development preview**. Use this checkout or the matching wheel for the commands above. The [release notes](docs/release/ALPHA_RELEASE.md) cover installation, verification and changes since v0.1.0a1.

- The runtime enforces tool permissions before execution, pauses public AI replies on a handoff request and records actions within a tenant and conversation.
- The billing example restricts public text and selects facts for one dispute. Other applications supply their own policies. [Integration boundaries](docs/guide.md#integration-boundaries)
- All state is in memory. Restarts lose deduplication, pause state and evidence. Live Chatwoot delivery, actual human acceptance, model quality, durable recovery and voice remain unverified. **Do not route production traffic to this preview.**

[Documentation](docs/README.md) · [Build and test](docs/guide.md#build-and-test) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
