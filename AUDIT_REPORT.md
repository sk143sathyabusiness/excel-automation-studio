# V2.6.0 — Sum-by-key copy mode and old-vs-new compare

- Added `engine.plan_grouped` and `engine.validate_grouped_config` (pure, no writes).
  Many filtered source rows are grouped by the match key and aggregated with `sum`,
  `max`, `min`, `count`, `first`, `last`, `latest` or `earliest` before the existing
  `transform` step. `engine.plan` is unchanged.
- `studio.preview` dispatches to the grouped planner when a pair has `mode: "grouped"`;
  preview, revise, approve, backup, restore and review pages work unchanged.
- Added read-only `studio.compare` and `POST /api/compare`: runs the per-row plan and
  the grouped plan on the same tables and returns per-cell diffs. It never writes,
  creates no preview/run row, and does not log a run.
- Frontend: copy-mode selector, per-operation aggregate picker, new Compare tab, new
  A5 Towel template button; `eta.js` labels the compare request.
- New template `templates/a5-towel-copy.json` registered at startup.
- Version identifiers bumped to 2.6.0 in `studio.py`, `web/index.html`, `web/app.js`,
  `Launch-Studio.bat` and `diagnose_workbook.py`.

Verification in this environment (Windows, Python 3.14, `reportlab` and `pyxlsb==1.0.10`
installed into the user site-packages; no `.venv` present):

- `python -m unittest discover -s tests -p "test_*.py"` — 125 tests OK (29 in the new
  `tests/test_aggregate.py`).
- `node tests/test_prompt.js` — 25 prompt parser tests passed; `node tests/test_eta.js` passed.
- `python tests/smoke_http.py` passed; `python tests/smoke_compare_http.py` passed.
- `python tests/audit_copy_real.py` on temp copies: legacy 2 updates, grouped 4 updates,
  shared values agree, original Input SHA-256 unchanged.
- Live server check on the real workbooks: `/api/compare` returns legacy 2 vs grouped 4
  updates; grouped preview reports 4 changes; Input hashes unchanged.
- End-to-end grouped write on temp copies through desktop Excel COM: preview 4 updates,
  approve verified 4 cells, row 22 SEW QTY corrected 2040 → 1325, restore succeeded,
  original Input hashes unchanged.
- Not run here: Playwright/Chromium mock tests (Playwright not installed), Windows
  installer batch execution, real LAN mode.
