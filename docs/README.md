# OpenCS documentation

Start with the [two-turn billing replay](../README.md#run-a-case). Use the [audit walkthrough](guide.md) to connect each result to a concrete record. The [roadmap](roadmap.md) separates the current offline scope from future integration work.

| Task | Reference |
| --- | --- |
| Compare batches and review expected failures | [Regression baselines](regression.md) |
| Explore the handoff timeline and trace failures | [Offline replay page](replay.md) |
| Import a de-identified conversation or run a batch | [Mapping and CI](billing-import.md) |
| Run the sample and reproduce a failure | [Billing commands](../opencs/examples/README.md) |
| Understand how the runtime is assembled | [Application ports](../opencs/application/ports.py) and [runtime](../opencs/application/runtime.py) |
| Check a delivery receipt | [Chatwoot handoff modes](../adapters/CHATWOOT_HANDOFF.md) and [webhook ingress](../adapters/CHATWOOT_WEBHOOK.md) |
| Understand evidence and state changes | [Handoff transitions](specs/handoff-lifecycle.json), [JSON schemas](specs/schemas/) and [offline event API](../opencs/api/README.md) |
| Build an installable preview | [Build and test](guide.md#build-and-test), [public inventory](release/public-files.json) and [publishing process](release/PUBLISHING.md) |

## Reference archive

The original specifications and decisions remain available in their original language. The approved [D1–D6 baseline](bootstrap/DECISIONS.md) governs [identity](specs/DOMAIN_MODEL.md), [events](specs/EVENT_SPEC.md), [handoff](specs/HANDOFF_SPEC.md), [policy](specs/POLICY_ROUTING_SPEC.md) and [evaluation](specs/EVALUATION_SPEC.md). [Architecture](specs/ARCHITECTURE.md) includes future plans. [Prior release records](execution/STATUS.md) describe earlier previews.
