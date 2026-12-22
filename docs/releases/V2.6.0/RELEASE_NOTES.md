# V2.6.0 — Sum-by-key copy mode and old-vs-new compare

- Preserve all V2.5.1 behavior: the per-row planner, prompt assistant, preview/approval,
  backups, restore, schedules and LAN mode are unchanged.
- New **Sum by key (aggregate copy)** mode: many filtered source rows are combined into
  one destination row per match key before writing. Aggregates: `sum`, `max`, `min`,
  `count`, `first`, `last`, `latest` (date), `earliest` (date). Existing operation,
  blank-source, condition and nonnegative-integer rules still apply.
- Grouped mode keeps formula cells protected, rejects destination/source Excel error
  cells, applies duplicate guards, honours source/destination filters and exact
  row/cell scopes, and does not support appending (unmatched source rows are reported).
- New **Compare old vs new** tab: runs the current one-to-one planner and the grouped
  planner on the same workbooks and returns a per-cell diff
  (`same`, `value_differs`, `only_old`, `only_new`). Read-only: it writes nothing,
  creates no run, and does not touch backups.
- New built-in template **A5 Towel — Sum by key copy**: `WIP A5 TOWEL*.xlsx` sheet
  `WIP-2026` (header row 3) → `A5 Towel Status*.xlsx` sheet `NOV` (header row 2),
  match Buyer+PO → BUYER+ORDER, sum Actual CUTTING QTY → CUT QTY, Sewing QTY → SEW QTY,
  Packed Qty → PACK QTY. Date columns remain per-run picks in the UI.
- Loading ETA now also labels the compare request.
- Update frontend/backend release identifiers to 2.6.0. Default port remains 8781;
  close the previous server first.

Tested on Windows (this machine) with Python 3.14 after installing `reportlab` and
`pyxlsb==1.0.10`: 125 Python tests, prompt and ETA Node tests, the existing HTTP smoke
and a new compare HTTP smoke all pass. Real-workbook read-only audit on temporary
copies of the two `Input/` workbooks reports legacy 2 updates / grouped 4 updates with
matching shared values, and original file hashes are unchanged. A full grouped
preview → approve → verified save → restore was also run through desktop Excel COM on
temp copies: 4 cells verified, row 22 SEW QTY corrected 2040 → 1325, restore clean,
originals untouched. The browser mock/Playwright suites were not run here (Playwright
not installed); installer batch files were not executed.
