# Excel Automation Studio V2.8.0 — audit report

Scope: cloud hosting split (Cloudflare Pages frontend, Render backend) and the
pure-Python XLSX/XLSM saver.

## Safety review

- **Preview stays read-only.** Preview, compare, export and download add no
  workbook writes. `xlsx_patch.apply_group` runs only from `studio.approve`
  after the existing hash and date checks, backup and manifest step.
- **Formula protection.** A changed cell that has `<f>` is rejected before any
  ZIP write. Formula cells are also listed as protected by the engine. An append
  whose template row has formulas is rejected on the Linux saver.
- **Failure safety.** The new ZIP is written to a `.studio.tmp` file, verified
  cell by cell from the saved file, then moved over the original. Any failure
  puts the original bytes back and removes the temp file.
- **Package integrity.** All ZIP entries are copied with their original info, so
  styles, shared strings, macros and other parts stay intact. `fullCalcOnLoad`
  is set on save so Excel recalculates formulas when the file opens.
- **Cloud access control.** In cloud mode, an `Origin` header must match
  `EAS_ALLOWED_ORIGINS` (exact or wildcard pattern). Every API call needs
  `X-Studio-Key` (or `key=` on GET downloads) when `EAS_ACCESS_KEY` is set. If
  cloud mode starts without a key, the server generates one and prints it to the
  log. `POST` calls still need the CSRF token.
- **Health check leaks nothing.** `GET /healthz` returns only `status` and
  `version`.
- **File access not widened.** `/api/workbook` uses the existing `path()` check:
  files must be in `Input` (local mode), `Workspace/Uploads` or an allowed folder,
  must be a supported workbook and must not be a lock file. In cloud mode `Input`
  is not in the allowed roots.
- **Upload limit unchanged.** 200 MB per request and 8 MB for JSON requests.
- **CSV guard unchanged.** Formula-injection protection still applies to CSV
  exports and CSV destinations.

## Known limits

- `.xls` and `.xlsb` original saves and `pdf_full` still need Windows desktop
  Excel. On Render they fail with a clear error; reports and exports still work.
- All users with the access key share one workspace and one access token.
- The access key is sent in download URLs (`?key=`) because plain download links
  cannot send headers. Treat the URL as private. Key is stored in browser local
  storage.
- Schedules use the server clock (UTC on Render).
- Cloudfront/Render configuration (CORS list, key, disk) is set by the operator;
  see `docs/DEPLOY.md`.
