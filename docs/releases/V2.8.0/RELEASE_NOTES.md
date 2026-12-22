# Excel Automation Studio V2.8.0 — Cloud hosting

V2.8.0 lets the app run in the cloud while keeping local mode unchanged.

## Frontend (Cloudflare Pages)

- `web/` is a static site. No build step. Output directory: `web`.
- `web/config.js` sets the backend URL: `window.EAS_API_BASE`. Leave it empty
  for local use. Add `?api=https://...` to the page URL to test a backend.
- `wrangler.toml` and `web/_headers` are added for Cloudflare Pages.
- The page shows the access key prompt when the backend asks for one.
- In cloud mode, local-only controls are hidden: server-side file path and
  automatic latest file.
- New **Download saved workbook** link after a save and in Run history.
- Clear errors when the backend cannot be reached or has a different version.

## Backend (Render)

- `render.yaml` Blueprint: Python 3.12, `pip install -r requirements.txt`,
  start `python studio.py --no-browser --host 0.0.0.0`, health check `/healthz`.
- Environment settings:
  - `EAS_HOSTED=1`: cloud mode. Only uploaded files are allowed.
  - `EAS_DATA_DIR`: data folder (for example `/var/data` on a Render disk).
  - `EAS_ALLOWED_ORIGINS`: comma list of browser origins. Wildcards work, for
    example `https://*.pages.dev`.
  - `EAS_ACCESS_KEY`: shared key. Sent as `X-Studio-Key`. Download links also
    accept `?key=`. If cloud mode starts without a key, the server generates one
    and prints it in the log.
- CORS headers, `OPTIONS` preflight, and an origin check for hosted requests.
- New `GET /api/workbook?path=...` downloads a saved workbook from an approved
  folder.
- New `GET /healthz` returns status and version without a key.
- `PORT` is used when set. Local default stays `127.0.0.1:8781`.

## Save XLSX without Excel (Linux/Render)

- New `xlsx_patch.py`: a standard-library saver for `.xlsx` and `.xlsm`.
- Used by `workbooks.apply_group` when `sys.platform != 'win32'`.
- Supports approved cell changes, appends from a formula-free template row, and
  new worksheets. The ZIP package is copied, so styles and macros stay intact.
- Formula cells are never overwritten. An append whose template row has
  formulas stops with a clear error.
- Every written cell is verified from the saved file. On failure the original
  file is put back.
- `.xls` and `.xlsb` original saves and full-sheet PDF still need Windows
  desktop Excel.

## Setup guide

- `docs/DEPLOY.md`: folder structure, Render steps, Cloudflare Pages steps,
  limits and checks.
