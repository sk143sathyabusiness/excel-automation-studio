<!-- PROJECTMEMORY:START -->
# ProjectMemory — Excel Automation Studio

Read `.ai/STATE.md` and `.ai/HANDOVER.md` before work. Git repo:
`sk143sathyabusiness/excel-automation-studio` (private), branch `main`, remote `origin`.
`Input/`, `Workspace/`, `settings.json` and bytecode are ignored and never committed.

## What this project is

Universal Excel Automation Studio V2.8.0 is a browser application. It runs locally
on Windows, or as a cloud app: static frontend on Cloudflare Pages (`frontend/`) and
Python API backend on Render (Linux) (`backend/`). It matches, filters, transforms and updates
Excel workbooks only after an explicit preview and approval. Main use case: built-in Atlas PPC workflow that updates
`STITCHED QTY` in an "OVER ALL MEETING" workbook from a "NON-WD" DPR workbook.

- Stack: Python 3.10+ (standard library HTTP server + SQLite), vanilla HTML/CSS/JS
  frontend with no npm build, ReportLab PDF, pyxlsb 1.0.10, pywin32 on Windows only.
- Everything runs locally. No CDN, no cloud, no AI model, no prompt code execution.
- Default URL: http://127.0.0.1:8781 (loopback only; optional authenticated TLS LAN mode).

## Commands

```bash
.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py" -v
.venv/Scripts/python.exe tests/smoke_http.py
node tests/test_prompt.js
node tests/test_eta.js
.venv/Scripts/python.exe backend/studio.py --no-browser --port 8781
.venv/Scripts/python.exe diagnose_workbook.py <workbook>
.venv/Scripts/python.exe setup_preflight.py path|runtime
```

On Windows, use `Setup.bat`, `Launch-Studio.bat`, `Install-Studio.bat` and
`Diagnose-Workbook.bat`. `Install-Studio.bat` copies to
`%LOCALAPPDATA%\ExcelAutomationStudio` and keeps existing `Input` and `Workspace`.

## Source layout

- `backend/studio.py`: HTTP backend, SQLite (workflows, runs, events, schedules, prompt
  library), preview/approve/revise/restore, backups, reports, drives, LAN auth,
  plus `compare` (`POST /api/compare`, read-only old-vs-new diff).
  `VERSION = "2.8.0"` must match `frontend/app.js` `CLIENT_VERSION`, `frontend/index.html`,
  `Launch-Studio.bat` and `diagnose_workbook.py`; boot templates are registered in
  `studio.py` (Atlas PPC and A5 Towel copy).
- `engine.py`: pure rule engine — `filter_ok`, `transform`, `key`, `plan`,
  `plan_grouped`, `validate_config`, `validate_grouped_config`, `AGGREGATES`
  (`sum|max|min|count|first|last|latest|earliest`), `previous_workday`, `suggest`.
  `plan_grouped` groups filtered source rows by match key, aggregates each operation,
  then runs `transform`; `plan` stays the per-row planner. 1-based columns. No file
  writes.
- `workbooks.py`: format validation, protocol readers (portable OOXML/XLSB, CSV,
  opt-in legacy COM), `load`, `discover`, `apply_group`, `export_table`, `full_pdf`,
  `colname`, `safe_csv`. Windows Excel COM only for writes and opted-in legacy reads.
- `portable.py`: read-only saved-value reader for `.xlsx/.xlsm/.xltx/.xltm/.xlsb`.
  Uses sparse row records and a 5,000,000-cell populated-data safety limit; never writes.
- `gridview.py`: read-only worksheet view query/sort/value listing, same filter engine.
- `setup_preflight.py`: Windows install path budget (120 chars) and dependency import
  checks (Pillow `_imaging`, ReportLab, pyxlsb, pywin32).
- `diagnose_workbook.py`, `configure_lan.py`: standalone read-only diagnosis and
  PBKDF2 LAN user config generator.
- `xlsx_patch.py`: pure-Python XLSX/XLSM cell saver for non-Windows hosts
  (approved changes, appends from formula-free template rows, new sheets).
- `frontend/`: static frontend (Cloudflare Pages output folder) — `index.html`,
  `config.js` (`window.EAS_API_BASE`), `style.css`, `app.js`, `eta.js`,
  `excel-view.js`, `prompt-parser.js`, `prompt-assistant.js`, `review-selection.js`,
  `_headers`.
- `render.yaml` (Render Blueprint), `wrangler.toml` (Cloudflare Pages),
  `docs/DEPLOY.md` (cloud setup and folder structure).
- `templates/atlas-ppc.json`, `templates/a5-towel-copy.json`: built-in Atlas PPC and
  A5 Towel sum-by-key workflow configurations.
- `tests/`: Python unittest suite (`test_*.py`, includes `test_aggregate.py` for
  grouped mode), Node parser/ETA tests, mock browser smoke scripts (Playwright),
  live HTTP smoke (`smoke_http.py`, `smoke_compare_http.py`), Windows Excel smoke,
  read-only audits (`audit_copy_real.py`).
- `Workspace/`: runtime data — SQLite DB, Reports, Backups, Uploads, Workflows.
  Do not delete user runtime data. `Examples/` holds safe sample CSVs.

## Hard rules (do not break)

- Never write to a workbook during discovery, loading, prompt parsing, preview or
  revision. Writes happen only in `approve` after hash/date rechecks and backups.
- Modern formats (`.xlsx/.xlsm/.xlsb/.xltx/.xltm`) must be read with `portable.py`.
  Never fall back to Excel COM for them. Legacy `.xls/.xlt` COM reads require
  `--legacy-excel-read`; default behavior is to reject with a Save As XLSX message.
- File paths are limited to `Input`, `Workspace/Uploads` and `settings.json`
  `allowed_folders`. Do not widen path checks or bypass Host/CSRF checks.
- Formula cells are protected. Never overwrite formulas or clear macros.
- No arbitrary code execution, no AI model, no external network inference. Unknown
  prompt instructions must be rejected, and ambiguous fields must ask the user.
- CSV exports must stay protected against formula injection (`safe_csv`/`csv_literal`).
- Keep tests passing; do not weaken assertions to hide failures.
- Changes to version must update `studio.py`,   `frontend/app.js` `CLIENT_VERSION`, `frontend/index.html`, `Launch-Studio.bat`, `backend/diagnose_workbook.py` and release notes
  together. The frontend refuses a backend with a different `X-Studio-Version`.
- Grouped mode (`mode: "grouped"`) keeps all preview/approval/backup/restore rules;
  it does not append unmatched rows (they are reported only). `/api/compare` must
  stay read-only: no writes, no runs, no backups.

## Conventions and gotchas

- Files are dense, compact Python/JS (short lines, semicolons). Match the existing line
  style in the file you edit; do not reformat whole files.
- Python code runs on Git Bash under Windows. Use forward-slash paths in shell.
- `pyxlsb` is pinned to `1.0.10`; `Launch-Studio.bat` verifies the pin and version.
- Cloud mode (`EAS_HOSTED` / `EAS_ALLOWED_ORIGINS`) checks the browser origin and
  requires `EAS_ACCESS_KEY` (`X-Studio-Key`, or `key=` on GET downloads). Keep the
  local Host check and CSRF token for local mode; never widen `ROOTS`.
- Native Excel COM saving, `.xls`/`.xlsb` original saves and full-sheet PDF require
  Windows desktop Excel. On Linux (Render), `.xlsx`/`.xlsm` saves use `xlsx_patch.py`;
  CSV saves, previews and XLSX/CSV/JSON/PDF report exports work too. Appending a
  template row that has formulas still needs Windows Excel.
- `Input/` contains real production workbooks. Treat them as read-only during
  development; test only on copies and verify hashes unchanged.
- `README.md` is the short overview and quick start. The full user guide is
  `docs/guide.md`. Release records live in `docs/releases/V2.6.0/` (and `V2.5.0/`).
- CI is `.github/workflows/ci.yml` (Python tests, Node tests, HTTP smoke).
  `.github/workflows/release.yml` builds a source ZIP for tags `v*`.
  `tests/test_version.py` fails if the five version locations differ.
- `.gitattributes` normalizes text to LF, keeps `.bat` as CRLF, marks binaries.
- No `graphify-out/` exists yet. If code changes are made, global rule says to build
  or update the graph; not yet initialized for this repo.
<!-- PROJECTMEMORY:END -->
