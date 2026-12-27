# Review offline regression cases

Run one numbered set of de-identified billing cases in the [viewer](replay.md) or with the command line. Use authorized, pre-redacted UTF-8 JSON files. The two interfaces share a portable `opencs.baseline.v1` file.

## Compare releases

1. Assign each case a stable, opaque top-level `case_id` such as `CS-017` using 3 to 8 digits. Keep that number when files are reordered or renamed. Unnumbered files use `F-` and the first 16 hex digits of the SHA-256 digest of their NFC-normalized basename, including the extension. A rename changes this fallback. Duplicate numbers or fallback keys are invalid. Use numbered cases for shared suites.
2. In **批量验收**, the initial data and prior results are synthetic. Select **导入案例** to replace the batch. The demo baseline is removed on first local import. A local baseline stays selected across later batches until cleared. Select **核对** to inspect the expected, previous and actual issues and event positions. Click **回放** to open the corresponding case. Returning preserves the filter.
3. Without a baseline, the default expectation is no issues and the observed handoff state. A case absent from a loaded baseline stays **新增案例** for that comparison. For a deliberately broken control, use **采用本次结果** only after checking its exact failure reasons and evidence. **预期通过** clears expected issues and retains the current lifecycle state. **还原预期** removes the edit. Replacing the batch or baseline also clears local edits.
4. **导出对比** downloads the comparison report with both the original and revised expectations. **保存基线** downloads the current expectations and this run's observations. When there are edits, review every changed ID and both signatures before confirming, including cases hidden by a filter. The new baseline uses the same v1 format and contains no edit history. Saving leaves the current comparison in place.
5. A baseline contains compact event locators, issue codes, stages, lifecycle state and opaque keys. It excludes filenames, original IDs, timestamps, tool results and messages. Keep it private. A filename digest is a matching aid and does not guarantee anonymity. A baseline is an editable expectation file. It does not authenticate evidence.

## Check an expectation change

In the nine-case demo, select **核对 → 采用本次结果** for CS-001. The request still specifies team 17 and the assignment still records team 9. Under **原基线**, CS-001 remains a new failure, six of nine cases match and CS-002 remains the only fix. The **手动调整** filter shows CS-001. Seven of nine now match **当前预期**. Use **还原预期** to return to the original comparison.

In the exported comparison, `expected`, `matches`, `status`, `matched`, `passed` and `counts` always use the original expectations. Each edited case adds `adjustment.expected` and `adjustment.matches`. Only reports with edits add `current.adjusted`, `current.matched` and `current.passed` for the whole batch. The two views share `total`, `previous` and `actual`. Unedited reports retain the CLI comparison shape.

Only a baseline can be used as a prior run. Import it with **导入基线** and load the next batch. A changed outcome, handoff state, code, step or evidence position requires review. A negative control that unexpectedly passes fails the regression check.

## Command line

Use a fresh directory outside your input folder for each baseline. Start with the two synthetic passing files.

```sh
python -m opencs.check --write-examples cases
python -m opencs.check --batch cases --save-baseline before.json
python -m opencs.check --batch cases --baseline before.json --output comparison.json
```

In the mapped fixture, change the final route's desk to 9. Run again with the same baseline and add `--save-baseline observed.json`. The new failure returns 1. Restore desk 17 and compare to `observed.json`. The case should now be fixed. The previous expectation stays in place when saving a new observation. Existing baseline files cannot be overwritten.

For reviewed negative controls, use the viewer to set expectations individually. The explicit `--accept-current --save-baseline reviewed.json` option captures **all** current signatures as expectations. Use it only after reviewing the whole suite. Saving alone never makes an existing failure pass that run.

| Report field | Meaning |
| --- | --- |
| `offline_passed`, `passed`, `failed`, `invalid` | Raw checks on supplied inputs, including expected negative controls |
| `comparison.passed` | All cases match the approved expectations, with no missing or invalid inputs |
| `comparison.cases` | Expected, prior and current signatures plus each comparison status |
| `new_failure`, `persistent`, `fixed` | A previously matching case regressed, a mismatch persists or a previous mismatch now matches |
| `expected_failure`, `unexpected_pass` | The negative control matched, or it passed when a failure was expected |
| `added`, `missing`, `invalid` | New ID awaiting review, absent ID or invalid input including an ambiguous ID |

Without `--baseline`, the normal batch exit codes still apply. With it, exit 0 requires every expectation to match. Exit 1 signals a difference, including added or missing cases. Exit 2 covers invalid data, duplicate IDs, invalid baselines or command errors. When all negative controls match, `comparison.passed` can be true while `offline_passed` is false. Resolve invalid and missing cases before saving a new baseline. Keep baseline and output files outside input folders.
