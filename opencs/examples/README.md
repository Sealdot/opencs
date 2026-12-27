# Packaged billing examples

Run `python -m opencs.check` for a two-turn handoff or `python -m opencs.check --case team-timeout` to investigate an uncertain team assignment. Both run in the installed package without credentials or external calls.

The original `python -m opencs.examples.billing` command uses assignment mode. Its `--fault` options cover a denied refund attempt, failed invoice query and uncertain public reply. Use `--case` for the AgentBot replays and `--output` to save a full trace.

[Case list](../../README.md#break-the-handoff) · [Audit walkthrough](../../docs/guide.md) · [Policy](data/policy.json) · [Scenario](data/scenario.json)

Use `python -m opencs.check --write-examples cases` followed by `python -m opencs.check --batch cases` to try both [de-identified formats](../../docs/billing-import.md). The four additional `--case` values exercise [synthetic responsibility transitions](../../docs/guide.md#simulated-responsibility).
