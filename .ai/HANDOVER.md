# Handover — Excel Automation Studio

Updated: 2026-12-22

## Before you change anything

1. Read `AGENTS.md`, `.ai/STATE.md` and this file.
2. Check whether a `.venv` exists. If not, either run `Setup.bat` on Windows or use a
   Python 3.10+ environment with `reportlab`, `pyxlsb==1.0.10` and (on Windows)
   `pywin32`.
3. Run the narrowest check for your change:
   - Python unit tests: `python -m unittest discover -s tests -p "test_*.py"`
   - Prompt / ETA JS: `node tests/test_prompt.js` and `node tests/test_eta.js`
   - HTTP flow: `python tests/smoke_http.py`
4. Never use `Input/` workbooks as scratch files. Copy them first and compare hashes.

## Where work usually goes

- **Rule/filter/operation behavior** -> `engine.py` + `tests/test_regressions.py`,
  `tests/test_preview25.py`, `tests/test_gridview.py`.
- **Sum-by-key / aggregate copy** -> `engine.plan_grouped` + `tests/test_aggregate.py`;
  compare view -> `studio.compare` (read-only `/api/compare`) +
  `tests/smoke_compare_http.py`, `tests/smoke_compare_mock.py`, UI `#compare`,
  `#runCompare`, `renderCompare` in `web/app.js` and `web/index.html`.
- **A5 Towel template** -> `templates/a5-towel-copy.json` (registered in `studio.py`
  boot list) + `#loadA5` button in the builder bar.
- **UI styling / guided flow** -> `web/style.css` (neutral light theme, white cards,
  grey `#f4f5f6` background, blue accent `#2d5bb8`), `.stepnum/.steplabel/.stepmark`,
  `#stepMessage` inline validation, `refreshStepStates`/`stepReady` in `web/app.js`.
- **Workbook reading / saving / exports** -> `workbooks.py`, `portable.py` +
  `tests/test_no_com_discovery.py`, `tests/test_upload_validation.py`.
- **API, preview/approve/restore, scheduling, LAN** -> `studio.py` + `tests/test_studio.py`,
  `tests/smoke_http.py`.
- **UI** -> `web/` (no build step) + mock smoke scripts in `tests/`; reload the page
  without cache. Bump `?v=` references only if needed by cache behavior.
- **Prompt grammar** -> `web/prompt-parser.js`, `web/prompt-assistant.js` +
  `tests/test_prompt.js`; keep instructions deterministic and reject unknown input.
- **Installer / path budget / dependency checks** -> `setup_preflight.py`,
  `Setup.bat`, `Install-Studio.bat`, `Launch-Studio.bat` +
  `tests/test_setup_preflight.py`.

## Known open items / next checks

- Real Windows verification is still outstanding for:
  - `Setup.bat` and `Install-Studio.bat` end-to-end, including the 120-char path
    relocation branch and Desktop shortcut.
  - `--legacy-excel-read` COM path and full-sheet PDF export.
  - LAN TLS server with `configure_lan.py` + `--lan-config`.
  - The V2.6.0 UI controls (copy-mode selector, aggregate picker, Compare tab,
    A5 template button) in a real browser against a live server. The earlier UI
    pass on V2.5.1 was checked in Chrome via `agent-browser`; Playwright is not
    installed, so `tests/smoke_*_mock.py` were not run.
- Native Excel COM grouped write was verified on V2.6.0 for temp copies of the two
  `Input/` workbooks (4 cells verified, row 22 SEW QTY 2040 -> 1325, restore
  clean, originals unchanged). Re-verify after any change to `workbooks.apply_group`.
- Both `Input/` workbooks were read successfully during the 2.6.0 audit (`WIP-2026`
  header row 3 -> `NOV` header row 2). If a new workbook does not open, use
  `Diagnose-Workbook.bat` and inspect `Workspace/Workbook-Diagnosis.json` (redact
  paths before sharing).
- Headless Chrome direct file upload (`POST /api/upload` with a `File` body) failed
  once with no `Content-Length`; curl upload with `X-Studio-Token` worked. Not yet
  diagnosed as a UI bug.
- No `graphify-out/` graph exists in this project.

## V2.8.0 notes

- Cloud split: frontend = `web/` (Cloudflare Pages, output dir `web`), backend =
  repo root on Render (`render.yaml`). Setup guide: `docs/DEPLOY.md`. Version
  set in `web/config.js` is not a version file; the five version locations are
  unchanged in count.
- Cloud env: `EAS_HOSTED`, `EAS_ALLOWED_ORIGINS`, `EAS_ACCESS_KEY`, `EAS_DATA_DIR`,
  `EAS_HOST`/`PORT`. With cloud mode and no key, the server generates one and prints
  it; tests set globals directly in `tests/test_cloud_hosting.py`.
- Non-Windows XLSX/XLSM saves go through `xlsx_patch.py` (regex/string edits to
  sheet XML, full ZIP copy, `fullCalcOnLoad`, verify cells, restore original on
  error). Windows still uses COM via `workbooks.excel()`. New sheet works; append
  template row with formulas is rejected on Linux. `pdf_full` still COM-only.
- The frontend calls `API_BASE + '/api/' + p`; downloads add `key=` when an access
  key is stored. Mock smoke scripts rely on empty API base and unchanged `/api/` path.
- Not verified live: Cloudflare Pages deploy, Render deploy, real browser against
  the hosted backend, big real-workbook save via `xlsx_patch.py` (only temp copies
  are safe for tests).

## V2.7.0 notes

- New routes: `/api/delete-workflow`, `/api/delete-schedule`, `/api/run-schedule`.
  Covered by `test_workflow_and_schedule_management` (backend only). The new
  Delete / Duplicate / Run now buttons were not clicked in a live browser.
- Built-in template names are listed in `studio.BUILTIN_WORKFLOWS`; if a new
  template file is seeded in `studio.py`, add its name there too.

## Release checklist (when bumping version)

- Update `VERSION` in `studio.py`, `CLIENT_VERSION` in `web/app.js`, version text
  in `web/index.html`, `Launch-Studio.bat`, and `diagnose_workbook.py`.
- Update `README.md`, `docs/guide.md`, `docs/releases/V<version>/RELEASE_NOTES.md`,
  `AUDIT_REPORT.md` and `TEST_RESULTS.txt`.
- Run Python and Node tests; record actual results, not assumptions.
- Do not deploy or upload anything without explicit user permission.
