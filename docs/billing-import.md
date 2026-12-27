# Check a de-identified billing conversation

Use Python 3.12 or 3.13 with the a5 source or installed wheel. The checker reads local UTF-8 JSON. It never runs a model, contacts a provider or sends a message.

For a visual timeline, open the [offline viewer](replay.md) and select **导入案例**. It reads the same de-identified event format. Earlier a3 and a4 templates remain compatible. The optional case number and [batch baselines](regression.md) support release comparisons.

## Try both formats

```sh
python -m opencs.check --write-examples cases
python -m opencs.check --input cases/billing-template.json
python -m opencs.check --batch cases --output review.json
```

The first command writes two synthetic cases and refuses to overwrite existing examples. [The template](../opencs/examples/data/billing-template.json) spans two customer turns. [The second export](../opencs/examples/data/billing-mapped.json) uses different column names, a single turn, team 17 and a required amount. Both should pass.

In the second file only, change `desk` on the `route` row from 17 to 9. Leave the expectation and transfer request unchanged. Run the batch again. The first case should fail with exit 1 and the second should still run.

```text
[1] CHECK  team_mismatch (events[8], events[11])  Check the configured team against the actual assignment.
[2] PASS
2 cases   1 passed   1 failed   0 invalid
```

Restore 17 and repeat the same command. Both cases should pass. Use the batch command directly as a CI step so its exit status controls the build. When testing an intentionally broken fixture, assert the expected reason as well as the exit code.

## Prepare one case

1. Export one authorized billing investigation locally. Use stable, opaque aliases for customer, tenant, conversation, invoice and action identifiers. Remove names, message text, credentials, full responses and unrelated fields before import. The reader cannot detect personal information hidden in allowed values. Keep case files private.
2. Set `format` to `opencs.billing.v1`. Put `tenant_id`, `conversation_id` and `customer_id` in `scope`. All are nonempty strings. Keep the inbox thread alias separate from the internal conversation ID.
3. Fill in `expect` from the independently approved routing and content configuration. Set `mode` to `agent_bot` or `assignment`, `external_conversation_id` to the expected inbox thread, `team_id` to a positive integer and `reply_template` to the approved template ID. Start `required_fields` with `plan` and `duplicate_charge`. Add `amount` or `invoice_id` if required.
4. Copy the ordered observations to `events`. Keep every attempted tool and outbound action, including failures. Preserve actual targets, receipts and the fields present in the submitted private note. Never reconstruct missing receipts from desired results.
5. Record the boolean `replay_unchanged` from a separate replay observation. A changed result or repeated action fails. Omit this field if unobserved. The result will include `replay_unverified` and will not pass.

## Map columns and events

Each row has a unique `ref`, `kind`, `tenant_id`, `conversation_id` and the originating turn's `event_id`. The first event starts a customer turn. The scope must match on every row. Reuse the same `event_id` until the next customer turn. A tool chain shares its `name` and `action_id`. Only `get_customer` and `get_invoice` are allowed.

| Event | Additional fields and checks |
| --- | --- |
| `event_received` | `customer_id`, timezone-aware ISO `occurred_at`, `intent` of `billing_dispute`. Turn times must be nondecreasing. |
| `tool_attempt` | `name`, `action_id`, `arguments` object with optional customer and invoice IDs. |
| `tool_prepared` | `name`, `action_id`, boolean `authorized`. A success requires a preceding grant in that turn. |
| `tool_succeeded` | `name`, `action_id`, `value` object. Project the plan string or duplicate-charge boolean plus optional numeric amount and invoice ID. Customer IDs and `stale`, `expired` or `expires_at` can invalidate a result. |
| `tool_denied`, `tool_failed`, `tool_unknown` | `name` and `action_id`. A denial follows an attempt directly. Failure and unknown follow preparation. A new attempt supersedes earlier facts from the same tool, even if an older result arrives last. |
| `reply` | Receipt fields, `template_id` and boolean `draft_replaced`. A public AI reply after the request fails. |
| `handoff_requested` | Unique `action_id`, requested `team_id`, `reason` of `refund_requires_approval`. Exactly one handoff per case. |
| `resolution_recorded` | `resolution` of `pending_human`. No refund execution or business resolution is inferred. |
| `context` | Receipt fields, `private` true and `facts` keyed by tool name. Each fact has a successful result's `ref` and the actual note's `fields`. Only the current and immediately preceding turn are eligible. |
| `assignment` | Receipt fields and the actual `team_id`. |
| `open` | Receipt fields and `state` of `open`. Only AgentBot mode includes this step. |

Receipt fields are `action_id`, `target` (the actual inbox thread), `delivery` (`sent`, `failed` or `unknown`) and the observed integer HTTP `status` when available. A confirmed send requires a 2xx receipt. Preserve the provider-specific outcome separately from HTTP success. For request `h`, use distinct child keys `h:context`, `h:assignment`, `h:open` in that order. Stop after a failed or uncertain action. A missing required receipt is unknown. Subsequent skipped steps are `not_run`.

The optional `mapping.columns` and `mapping.kinds` dictionaries translate source names to canonical names, for example `{"columns":{"desk":"team_id","type":"kind"},"kinds":{"route":"assignment"}}`. They apply only to event columns and event names. Flatten nested source records before import. Unknown fields, ambiguous aliases, mixed scopes and duplicate references are rejected. Import is local and declarative.

## Record human service observations

A single `opencs.billing.v1` case can append scoped callback events in recorded order. Download the synthetic service example from **导入案例 → 接单模板**. Older files may omit all callbacks. Assignment and successful HTTP responses alone leave human acceptance unverified.

Each callback uses the usual tenant, conversation and unique record reference. Provide the same `customer_id`, its own stable `event_id`, a `handoff_id` matching the original handoff request’s `action_id`, the observed `source` and integer `attempt`, `expected_version` and `version`. Use a timezone-aware optional `occurred_at`. Never create acceptance or a timestamp from an assignment receipt. The initial request starts at attempt 1 and version 1.

| Event kind | Required source | Allowed state change |
| --- | --- | --- |
| `handoff_accepted` | `human_acceptance` | Requested to accepted |
| `handoff_in_progress` | `human_reply` | Accepted to in progress, an explicit first reply |
| `handoff_failed` | `failure` | Requested or in progress to failed |
| `handoff_retried` | `retry` | Failed to requested, increment attempt |
| `handoff_completed` | `completion` | In progress to completed |
| `handoff_cancelled` | `cancellation` | Requested to cancelled |

Each valid change requires the current expected version and advances it by one. Only retry increments the attempt and clears pickup evidence for the current attempt. A callback redelivery with the same event ID and identical event fields, apart from the unique row reference, is recorded as a duplicate. Changed payloads, stale attempts, mismatched sources, IDs, versions and illegal edges are rejected without advancing state. Mixed tenant, conversation or customer scopes invalidate the file. A terminal failed or cancelled handoff calls for review. These checks use the approved [D2/D3 transitions](specs/HANDOFF_SPEC.md). They never resume AI, verify real identities, call a provider or mark the billing dispute resolved.

## Read the report

- `--batch` takes one or more files or directories. Files follow command order. Each directory expands to its immediate `*.json` entries in filename order. Keep output outside input directories and separate from source files.
- Exit 0 means all cases passed. Exit 1 means at least one failed check. Exit 2 means invalid arguments, input or output. Invalid file contents take precedence over failing checks. Other files still run.
- `cases[].index` starts at 1. Within an import, `events[0]` means the first event. A runtime trace uses its local audit references. Each issue retains its first evidence locators and suggested action. Event imports also include all distinct occurrences with the affected stage, event location, expectation and observation. Missing steps have a null event location. Compact reports omit file names, message text, tool payloads and source identifiers.
- `receipts` retain the reported delivery and HTTP status independently of sequence checks. An operation recorded after a required stop is `after_stop`. An out-of-order action may be `out_of_order`. A skipped step remains `not_run`. Late superseded queries remain visible in `superseded_results`.
- Optional `lifecycle.history` records the applied, duplicate and rejected callbacks with the state after each observation. `recorded` for pickup or first reply means the file contains valid observations for the current attempt.
- `offline_passed` covers only the observations provided. Imported cases have `scenario_passed: null` because the full runtime decision audit is absent. The template ID cannot establish the wording sent. The checker does not authenticate the source, verify an actual person or infer delivery from a queue assignment. The [full trace walkthrough](guide.md) covers the separate D6 evaluation and synthetic lifecycle cases.
