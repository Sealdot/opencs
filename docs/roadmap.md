# OpenCS roadmap

OpenCS helps support engineering teams verify what an AI agent did, what it passed to the support inbox and what still needs a human decision. The current example follows a single B2B billing dispute.

## Available in this checkout

- Inspect offline billing runs with `python -m opencs.check`. Recheck a saved trace without a provider connection.
- Carry selected facts into the next turn, retain their audit references and flag missing evidence.
- Keep refund execution outside the AI runtime. Use approved public text in the billing example.
- Check each AgentBot step independently. Preserve unknown outcomes and pause AI replies until responsibility is explicitly decided.
- Review a de-identified case in the [offline viewer](replay.md) and jump from failures to the underlying events.
- Map [de-identified events](billing-import.md) to two offline billing fixtures and check an ordered batch in CI.
- Reproduce conflicting target, receipt, authorization and AI pause evidence. Show a private brief with sources and missing facts.
- Import explicit acceptance, first reply, failed attempts and late callbacks. Keep synthetic exercises separate.
- Preview column mappings and compare reviewed batches with [portable regression baselines](regression.md).

## Next decisions

| Priority | Deliverable | Evidence needed before expanding |
| --- | --- | --- |
| 1 | Measure independent reuse of the offline checker | A team imports its own de-identified case, reruns it on a later change and identifies an additional defect or saves diagnosis time |
| 2 | Verify a real handoff in a controlled Chatwoot environment | Separate evidence for queue delivery, explicit acceptance and the first human response |
| 3 | Persist event claims, responsibility and action receipts | Concurrent and post-crash replays preserve pauses and reconcile uncertain actions without duplicate sends |

Real provider validation is a later milestone. Keep voice, cross-channel matching, dynamic routing and new provider adapters out of the current preview. The inbox, CRM and financial approval system remain external.
