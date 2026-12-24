# Project State — Excel Automation Studio

Updated: 2026-12-24

## Live deployment fix (2026-12-24)

- The Render service `excel-automation-studio` was built from `backend_rust/`
  (rootDir) and served the incomplete Rust API, so upload/preview answered
  `Not implemented`. The service now builds the root `Dockerfile` (Python
  backend): rootDir empty, dockerfilePath `./Dockerfile`, dockerContext `.`,
  health check `/healthz`, stable `EAS_ACCESS_KEY`, allowed origins include the
  Pages site and its preview subdomains.
- Verified live: healthz 2.8.0, CORS header for the Pages origin, upload 200,
  discover, preview 1 update; browser: key prompt accepted, upload and
  workbook list OK. `frontend/app.js`/`eta.js` now say "Studio server" instead
  of "local server".
- Free plan: uploaded files and workflows are lost on restart or deploy.

## Current version

- Release: **V2.8.0** — cloud hosting: static frontend for Cloudflare Pages, API backend for Render, pure-Python XLSX/XLSM saver.
- `VERSION = "2.8.0"` in `studio.py`; frontend (`CLIENT_VERSION`), `web/index.html`,
  `Launch-Studio.bat` and `diagnose_workbook.py` carry the same identifier.
- Default port: **8781**, loopback only (`127.0.0.1`).
- Git repo: `sk143sathyabusiness/excel-automation-studio` (private), branch `main`, remote `origin`. Initial commit `cdd12a7` pushed 2026-12-22. `Input/`, `Workspace/`, `settings.json` and bytecode are ignored via `.gitignore`.
- Preview result downloads: `workbooks.xlsx_export` (stdlib XLSX writer, no COM), `studio.export_preview` + `POST /api/preview-export`, `#resultLinks` in the review panel (XLSX/CSV/JSON/PDF, plus `zip` = all four formats + `1-exceptions.csv`; original workbook is not changed). The exceptions link shows in `#resultLinks` when exceptions > 0.
- Repo extras (2026-12-22): `.github/workflows/ci.yml` (Python tests, Node checks, HTTP smoke), `.github/workflows/release.yml` (source ZIP + GitHub Release on tags `v*`), `tests/test_version.py` (version consistency across `studio.py`, `web/app.js`, `web/index.html`, `Launch-Studio.bat`, `diagnose_workbook.py`), `.gitattributes`. Docs: short `README.md`, full guide `docs/guide.md`, release records under `docs/releases/V2.7.0/`, `V2.6.0/` and `V2.5.0/`. Verified: 130 Python tests OK, 25 prompt tests, ETA check, HTTP smoke.

## Unreleased (working tree, 2026-12-23)

- `backend_rust`: users, sessions, password change and bell notifications.
  SQLite tables `users`/`sessions`/`notifications`; PBKDF2-HMAC-SHA256 (300k rounds);
  seeded `admin` master admin (`EAS_ADMIN_PASSWORD` or a printed random temporary
  password); routes `/api/login`, `/api/logout`, `/api/me`, `/api/change-password`,
  `/api/users`, `/api/notifications`, `/api/notifications/read`; bootstrap reports
  `role` and `must_change_password`. Bell recipients: admins + master admins +
  the affected user. 7 Rust unit tests (`cargo test`), live HTTP check passed.
- `frontend/`: account chip, notification bell with unread badge, temporary-password
  banner (dismiss per browser session), sign-in, account, change/reset password,
  bell and Team & users dialogs (`index.html`, `app.js`, `style.css`). The account
  UI is feature-detected: it stays hidden when the backend has no `/api/me`
  (Python backend). Session token kept in `localStorage` (`studioSession`),
  sent as `X-Studio-Session`.
- Rust CORS fix: `expose_headers(Any)` so the browser can read `X-Studio-Version`
  from the Render backend (previously cross-origin requests failed the version
  check).
- Browser check (agent-browser, Chrome): sign-in, banner, bell badge + mark read,
  self password change, admin user creation, admin reset, member restrictions,
  dismiss-per-session, and the hidden UI against the Python backend all verified.
- Render blueprint switched back to the Python backend (`render.yaml`: runtime
  python, `python backend/studio.py --no-browser --host 0.0.0.0`, free plan).
  Uploads failed in the cloud because the deployed Rust backend returns
  "Not implemented". Verified locally with the same start command + hosted env:
  `/healthz` OK, bootstrap 200 with key / 401 without, CSV upload and discover OK.
  The Rust backend (with accounts/notifications) stays in the repo.

## V2.8.0 additions

- `xlsx_patch.py` + `workbooks.apply_group` routing on non-Windows: approved XLSX/XLSM
  cell changes, formula-free template-row appends, new sheets; cells verified after
  save; original restored on failure. `studio.approve` pre-check allows `.xlsx`/`.xlsm`
  on non-Windows.
- `studio.py` env config: `EAS_HOSTED`, `EAS_ALLOWED_ORIGINS` (CORS allow list,
  wildcard patterns), `EAS_ACCESS_KEY` (auto-generated in cloud mode if unset, printed
  at startup), `EAS_DATA_DIR`, `EAS_HOST`/`PORT`; `/healthz` (open), `GET /api/workbook`
  (validated download), `OPTIONS` preflight, `Denied` -> HTTP 401 with
  `access_required`, bootstrap `cloud`/`mode`/`access_key_required`. Cloud mode keeps
  only `DATA/Uploads` in `ROOTS`.
- `web/config.js` (`window.EAS_API_BASE`, `?api=` override), `web/app.js` API base,
  access-key prompt stored in localStorage, cloud-aware file panel, saved-workbook
  download links in receipt and history, `web/_headers`.
- Deploy files: `render.yaml` (Starter + 1 GB disk at `/var/data`, `/healthz`),
  `wrangler.toml` (`pages_build_output_dir = "web"`), `docs/DEPLOY.md`, release
  notes `docs/releases/V2.8.0/`.
- Tests: `tests/test_cloud_hosting.py` (XLSX patch changes/append/new sheet, formula
  guard, hosted CORS/key/healthz/download/upload), `tests/test_version.py` message check.

## V2.7.0 additions

- `studio.workflow_delete(name)` + `POST /api/delete-workflow`: deletes a saved
  workflow and its schedules; `BUILTIN_WORKFLOWS` (Atlas PPC, A5 Towel) cannot be
  deleted.
- `studio.schedule_delete(name, owner)` + `POST /api/delete-schedule`: owner-checked.
- `studio.schedule_run(name, owner)` + `POST /api/run-schedule`: creates a normal
  read-only preview (`scheduled=True`) for the schedule's workflow.
- Frontend `loadWorkflows()`: Delete button for non-built-in workflows; Duplicate
  saves a unique copy at once; schedule cards show Run now and Delete.
- Tests: `test_workflow_and_schedule_management` in `tests/test_studio.py`.

## V2.6.0 additions

- `engine.plan_grouped` / `engine.validate_grouped_config` / `engine.AGGREGATES`:
  group filtered source rows by the match key and combine each operation with
  `sum|max|min|count|first|last|latest|earliest` before `transform`. `engine.plan`
  is unchanged.
- `studio.preview` dispatches to `plan_grouped` when a pair has `mode: "grouped"`.
- `studio.compare` + `POST /api/compare`: read-only per-cell diff of the per-row plan
  vs the grouped plan; writes nothing, creates no run.
- Frontend: `#copyMode` selector, per-operation aggregate picker, Compare tab
  (`#compare`, `#runCompare`, `renderCompare`), `loadA5` button, `eta.js` compare label.
  Frontend boot check rejects any backend whose `X-Studio-Version` differs from
  `CLIENT_VERSION`.
- Template `templates/a5-towel-copy.json` ("A5 Towel — Sum by key copy"), registered
  on startup. WIP-2026 (header 3) → NOV (header 2), Buyer+PO → BUYER+ORDER, sum
  cols 18→18, 26→20, 30→23.
- Tests: `tests/test_aggregate.py` (29), `tests/smoke_compare_http.py`,
  `tests/audit_copy_real.py`, `tests/smoke_compare_mock.py` (needs Playwright).

## What is in place

- Workbook engine with match, guards, nested AND/OR filters, date logic
  (previous working day, Mon–Sat default), operations, formula protection, duplicate
  handling, append planning, arithmetic replay fingerprints.
- Portable read-only OOXML + XLSB readers (`portable.py`); legacy XLS/XLT COM reads
  opt-in only.
- Local HTTP server + SQLite persistence: saved workflows, run history, schedules,
  prompt library (history, templates, synonyms, phrase patterns).
- Immutable preview snapshots + selective revision + separate approval; backups with
  hash manifest and verified restore.
- Preview result downloads: `studio.export_preview` (`POST /api/preview-export`) writes
  `N-results.xlsx|csv|json|pdf` into `Workspace/Reports/<run>/` for an existing preview.
  The review panel has XLSX / CSV / JSON / PDF buttons (`#resultLinks`). It never
  changes a workbook, creates no run and makes no backup.
- `workbooks.xlsx_export` writes result tables as XLSX with the standard library only
  (no Excel COM); `workbooks.export_table` uses it for `.xlsx` reports.
- Offline basic-English/structured prompt assistant parsed in the browser
  (`web/prompt-parser.js`, `web/prompt-assistant.js`); no AI model.
- Excel-style worksheet view with sort, search and header filters (`gridview.py`,
  `web/excel-view.js`).
- Multi-sheet-pair workflows (up to 30 pairs), outputs: original, new sheet, xlsx,
  csv, json, table PDF, full-sheet PDF, custom PDF.
- Optional authenticated TLS LAN mode via `configure_lan.py` and `--lan-config`.
- Atlas PPC built-in template (`templates/atlas-ppc.json`): 8-field match K–R,
  source BH previous working day, destination B = RUNNING, source BI -> destination CI
  `STITCHED QTY` keep-highest nonnegative integer, duplicate guard Order No + Design No.
- A5 Towel sum-by-key template (`templates/a5-towel-copy.json`): WIP-2026 header 3 ->
  NOV header 2, Buyer+PO -> BUYER+ORDER, sum Actual CUTTING QTY / Sewing QTY /
  Packed Qty into CUT QTY / SEW QTY / PACK QTY.

## Verified vs unverified

- V2.8.0 (Windows, Python 3.14): 136 Python tests OK (6 new in
  `tests/test_cloud_hosting.py`), `node --check web/app.js` + `web/config.js`,
  25 prompt tests, ETA check, `smoke_http.py` PASS. Temporary hosted-mode HTTP
  check (CSV upload, preview 1 update, approve verified, `/api/workbook` with key
  200 / without key 401, xlsx export, report download) OK. Temp-copy real A5 save
  via `xlsx_patch` (Linux path simulated): preview 4 updates, approve verified 4
  cells (T4 6511, R10 30001, T22 1325, T24 12100), restore clean, both `Input/`
  hashes unchanged. GitHub CI and Release (tag `v2.8.0`) succeeded; asset
  `ExcelAutomationStudio-v2.8.0.zip` published. Not checked live: Cloudflare
  Pages and Render deploys, browser access-key prompt, opening patched XLSX in
  desktop Excel.

Earlier release records are in `docs/releases/V2.6.0/`, `V2.7.0/` (`TEST_RESULTS.txt`, `AUDIT_REPORT.md`); V2.8.0 records are in `docs/releases/V2.8.0/`:

- V2.6.0 (Windows, Python 3.14 with reportlab 5.1.3 + pyxlsb 1.0.10 in user
  site-packages, no `.venv`): 125 Python tests (29 new in `test_aggregate.py`),
  25 Node prompt-parser tests, ETA checks, `smoke_http.py` and
  `smoke_compare_http.py` passed.
- Real-workbook read-only audit (`tests/audit_copy_real.py`, temp copies): legacy
  2 updates, grouped 4 updates, shared values agree, original `Input/` SHA-256
  unchanged (506 source rows, 71 destination rows, 61 groups, 25 matched).
- Live `/api/compare` on the real files: `same 2, value_differs 0, only_old 0,
  only_new 2` (legacy 2 vs grouped 4 updates); grouped preview 4 updates; files
  unchanged.
- End-to-end native Excel COM on temp copies: approve verified 4 cells, row 4
  SEW QTY 6456 -> 6511, row 22 SEW QTY 2040 -> 1325, restore succeeded, original
  `Input/` SHA-256 unchanged.
- Preview result downloads checked on CSV copies by a temporary HTTP script and in
  Chrome via `agent-browser` (button click produced `1-results.xlsx`, original file
  unchanged). `tests/test_studio.py` has 2 new tests; Python suite: 127 tests OK.
- V2.5.1 records (Linux run) remain in the V2.5.0/V2.5.1 files: 96 Python tests,
  historical Atlas audit 23 filtered rows / 10 CI updates, original hashes unchanged.
- Chromium UI tests used mocked API responses; `smoke_compare_mock.py` follows
  the same pattern. Earlier UI work (neutral light theme, guided steps, preview
  status notice, inline step messages) was checked in Chrome via `agent-browser`
  on V2.5.1 before the 2.6.0 bump. Playwright is not installed here, so
  `tests/smoke_*_mock.py` were not re-run after 2.6.0.
- **Not verified here:** Windows installer/batch files, full-sheet PDF, legacy COM
  reading, real LAN deployment, encrypted/protected workbooks, every legacy format,
  and the new 2.6.0 UI controls (copy mode, Compare tab, A5 template button) in a
  live browser.

## Data and runtime state

- `Input/` holds two real production workbooks (A5 Towel status and WIP A5 Towel).
  Treat both as read-only; never modify them without explicit approval.
- `Workspace/` holds runtime data only when the server has run; subfolders are empty
  in the clean package.
- `settings.json` does not exist yet; `settings.example.json` shows `allowed_folders`.
- `.venv` does not exist in this checkout; `reportlab` and `pyxlsb==1.0.10` were
  installed into the user site-packages on this machine to run the tests.

## Open constraints

- Any change to workflow behavior must update release notes/audit records and be
  covered by focused tests.
- Keep `README.md` claims consistent with what was actually verified on Windows vs Linux.
- Do not expand file access, disable formula protection, or add network/AI calls.

## Move / cut, file copy and source-rows sheet (2026-12-24)

- **Move / cut** (pair flag `move`): `engine.plan` returns `clears` for the source cells
  that fed a written change, and `summary.source_clears` counts them. Source formula
  cells are never cleared; a cell shared by several copies is cleared once. Sum by key
  mode rejects move. `approve` writes destination and source in one pass per file, with
  one backup, hash recheck and verified clear per file, so restore rolls both back.
- **Copy file** (`POST /api/file-copy`): duplicates a workbook inside an approved folder,
  never overwrites (adds " (2)"), verifies bytes. No workbook content changes.
- **Source-rows sheet** (`new_sheet_from: "source"`): the New worksheet output holds the
  filtered source rows as they are, with all source columns, instead of the result table.
- Verified locally on Windows: CSV move end-to-end (preview, approve verified 4 cells,
  restore rolled both files back), XLSX writer clear + new sheet, source-rows preview.
  The Windows Excel COM save path was NOT verified: this machine had several stale
  EXCEL.EXE automation processes and COM returned RPC/interface errors on every approve,
  including with move and new sheet switched off (so not caused by this change).
- `tests/test_move.py` covers the engine clears, formula skip, dedupe, grouped refusal
  and the CSV/XLSX clear writes.
