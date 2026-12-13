# OpenCS roadmap

OpenCS helps support engineering teams verify what an AI agent did, what it passed to the support inbox and what still needs a human decision. The current example follows a single B2B billing dispute.

## Available in this checkout

- Inspect offline billing runs with `python -m opencs.check`. Recheck a saved trace without a provider connection.
- Carry selected facts into the next turn, retain their audit references and flag missing evidence.
- Keep refund execution outside the AI runtime. Use approved public text in the billing example.
- Check each AgentBot step independently. Preserve unknown outcomes and pause AI replies until responsibility is explicitly decided.

## Next decisions

| Priority | Deliverable | Evidence needed before expanding |
| --- | --- | --- |
| 1 | Make it easier to map a team's de-identified support events into a replay | A second synthetic fixture maps to the same checks without modifying the runtime |
| 2 | Verify a real handoff in a controlled Chatwoot environment | Separate evidence for queue delivery, explicit acceptance and the first human response |
| 3 | Persist event claims, responsibility and action receipts | Concurrent and post-crash replays preserve pauses and reconcile uncertain actions without duplicate sends |

Real provider validation is a later milestone. Keep voice, cross-channel matching, dynamic routing and new provider adapters out of the current preview. The inbox, CRM and financial approval system remain external.
