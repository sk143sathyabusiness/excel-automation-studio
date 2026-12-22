# Excel Automation Studio V2.8.0

A web app that copies, updates and cleans data between Excel sheets. It
previews every change before it saves anything. Files stay on your computer in
local mode. It can also run as a cloud app: static frontend on Cloudflare
Pages, API backend on Render.

## What it does

- Matches rows between a source sheet and a destination sheet, then copies or
  combines selected columns (sum by key, highest value, latest date and more).
- Checks rules, filters, duplicate keys, formula-protected cells and blank
  values before you approve.
- Shows a full preview: cell changes, exceptions, new rows, before/after view.
- Saves only after you tick the confirmation box. It keeps a backup and checks
  the saved cells on disk, with one-click restore.
- Exports the preview results as XLSX, CSV, JSON or PDF. "All formats (ZIP)"
  also includes the exceptions list.
- Saves reusable workflows and daily schedules. You can duplicate, delete,
  export and import them. Run a schedule now when you do not want to wait.
- Supports XLSX, XLSM, XLSB, XLS, CSV and ODS workbooks. Modern formats are
  read without Excel. Without Excel, XLSX, XLSM and CSV saves also work.

## Quick start (local, Windows)

Python 3.11 or newer:

1. Download the release ZIP from
   [Releases](https://github.com/sk143sathyabusiness/excel-automation-studio/releases),
   or clone this repository.
2. Extract to a short folder, for example `C:\EAS`.
3. Run `Setup.bat`, then `Launch-Studio.bat`.
4. Open http://127.0.0.1:8781 if the browser does not open by itself.

First use copies of your production workbooks. Keep real workbooks out of Git:
`Input/` and `Workspace/` are ignored.

## Cloud hosting (Cloudflare Pages + Render)

The frontend is the static site in `frontend/`. The backend is the Python API in
`backend/`. Step-by-step setup is in [docs/DEPLOY.md](docs/DEPLOY.md).

- **Frontend:** Cloudflare Pages, connected to this GitHub repository. Build
  command empty, output directory `frontend`. Set the Render URL in
  `frontend/config.js`.
- **Backend:** Render web service or Blueprint (`render.yaml`). It needs
  `EAS_ALLOWED_ORIGINS`, `EAS_ACCESS_KEY` and a data folder for uploads.
- Without Windows Excel (Linux/Render), XLSX, XLSM and CSV saves work. XLS/XLSB
  original saves and full-sheet PDF still need Windows desktop Excel.

## Documentation

- [Deploy guide](docs/DEPLOY.md): Cloudflare Pages + Render setup, folder
  structure, limits.
- [Full guide](docs/guide.md): setup, templates, prompt assistant, workflow
  fields, outputs, backups, LAN mode, limits and testing.
- [V2.8.0 release notes](docs/releases/V2.8.0/RELEASE_NOTES.md)
- [V2.7.0 release notes](docs/releases/V2.7.0/RELEASE_NOTES.md)
- Older releases: [V2.6.0](docs/releases/V2.6.0/RELEASE_NOTES.md),
  [V2.5.0](docs/releases/V2.5.0/RELEASE_NOTES.md)

## Tests

```bash
python -m unittest discover -s tests -p "test_*.py"
node --check frontend/app.js
node --check frontend/config.js
node tests/test_prompt.js
node tests/test_eta.js
python tests/smoke_http.py
```

CI runs these checks on every push to `main`. A tag like `v2.8.0` builds a
source ZIP and attaches it to a GitHub Release.

## Checks and safety

- No writes during preview. Formula cells are protected by default.
- Local mode requires the correct Host header and a CSRF token for changes.
- Cloud mode checks the browser origin and needs a shared access key.
- CSV exports guard against formula injection.
- LAN mode (optional) uses HTTPS and password login.
