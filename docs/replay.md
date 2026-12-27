# Replay one handoff offline

Open the supplied **OpenCS-Replay.html** in a current Chromium browser. It works from a local file without a server, accounts or a Python installation. The Chinese interface opens with a synthetic routing error.

To build the same file from the source checkout or an installed a5 wheel, run the following once in a writable directory. The command never overwrites an existing file.

```sh
python -m opencs.replay --output OpenCS-Replay.html
```

## Walk through a case

1. Check the first example. The request specifies team 17 and the assignment records team 9 despite HTTP 200. Select **关联证据** to jump between #09 and #12. The report calls these positions `events[8]` and `events[11]`.
2. Select **全部事件** to see every record, including individual query attempts, grants and results. **关键步骤** groups adjacent related records. The player visits every event at a fixed interval. Use the arrows, timeline slider and speed control to review a step. Incoming messages and explicitly timed service callbacks show UTC timestamps. Other events retain file order.
3. Select an event to inspect its position and available receipt. Select **失败分析** to return to the reasons. The arrows next to a reason cycle through distinct issues. Each code links to the affected events and related evidence. Missing steps are distinguished from the records used to diagnose them. Replay observations apply to the case as a whole.
4. Try the other examples for normal two-turn delivery, field mapping, a rejected note, uncertain assignment and multiple failures. Skipped steps stay visible. Assignment-only mode omits the open step when absent.
5. **导出报告** saves a compact JSON review with stable reason codes and event positions. A passing check covers only the supplied observations. It cannot verify human acceptance, a refund, the exact message wording or the full D6 runtime audit.

Select **查看接单演练** to inspect four independent synthetic runtime timelines for explicit acceptance, a first human reply, an unanswered assignment and a late callback after retry. Their audit positions belong to separate runs. They never add acceptance evidence to an imported case.

## Import a de-identified case

Select **导入案例** to download the standard, mapped or service template. Follow the [field and privacy guide](billing-import.md) to prepare one authorized case. Choose or drop a UTF-8 JSON file. A rejected single import leaves the current replay visible. **字段映射与预检** shows aliases, missing fields, unexpected columns, scope errors and a preview of the normalized sequence. Select the destination field for each alias, map the event types and inspect the first affected row before replay. **保存映射** exports only column and event aliases. Ensure aliases contain no sensitive data. Use **导入映射** to apply this configuration again. **用此映射批量验收** overrides embedded aliases for the selected files.

Multi-select opens [batch comparisons](regression.md). Each batch replaces the current one and keeps invalid inputs visible. The browser accepts up to 100 files totaling 20 MiB per batch. Explicitly clear a batch to discard it. Refreshing clears all in-memory data.

- The viewer accepts `opencs.billing.v1` with standard or mapped fields. Raw provider data, full runtime traces, saved reports and batch lists are unsupported. Use [the CLI](guide.md) for trusted runtime audits and batches.
- Each file is limited to 2 MiB, 2,000 events, 32 JSON levels and safe JavaScript integers. Use ISO calendar timestamps with a timezone such as `2026-09-07T08:00:00Z` or `2026-09-07T16:00:00+08:00`. The CLI supports additional Python ISO forms.
- Replace identifiers with opaque aliases and remove messages, names and secrets **before** import. The viewer cannot detect personal data concealed in permitted fields. It displays time, team numbers and receipt status. It omits file names, identifiers, message bodies and raw query values from the exported report.
- Files are read in browser memory. The page contains only local assets and synthetic examples. It uses no network, analytics or browser storage. Only explicit downloads write files. Keep source cases and reports private.

## Regression checks

The Python suite compares browser reports against the CLI, including ordering, evidence positions and errors. Node 22 or later runs the JavaScript comparisons. The page and the Python runtime require no Node installation.

With the Playwright Node package available and a local Chromium browser, run the optional browser checks in an isolated headless context. Set `CHROME_CHANNEL=chrome` to use installed Chrome.

```sh
node tests/replay_browser.cjs OpenCS-Replay.html
```
