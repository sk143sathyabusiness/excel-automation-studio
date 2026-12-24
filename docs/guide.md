# V2.8.0 — Cloud hosting: Cloudflare Pages frontend + Render backend

- The frontend in `web/` is now a deployable static site for **Cloudflare Pages**. `web/config.js` holds the backend URL (`window.EAS_API_BASE`); `?api=<url>` overrides it for a test. `wrangler.toml` and `web/_headers` are included.
- The backend is ready for **Render** (Linux): `render.yaml` Blueprint, `PORT` support, `EAS_DATA_DIR` persistent data folder, `/healthz` health check, CORS for `EAS_ALLOWED_ORIGINS`, and a shared access key (`EAS_ACCESS_KEY`, sent as `X-Studio-Key`). The page asks for the key on first use and stores it in the browser.
- Cloud mode hides the local-only server path and "automatic latest file" boxes. After a save, **Download saved workbook** appears in the receipt and in Run history.
- New pure-Python XLSX/XLSM saver (`xlsx_patch.py`) used when Windows Excel is not available: approved cell changes, append from a formula-free template row, and new worksheets. Formula cells are still protected. `.xls`/`.xlsb` original saves and full-sheet PDF still need Windows desktop Excel.
- Step-by-step setup and folder structure: `docs/DEPLOY.md`.
- Release identifiers updated to 2.8.0. Local mode and the default URL http://127.0.0.1:8781 are unchanged.

---

# V2.7.0 — Workflow and schedule management

- Saved workflows have **Delete**. Deleting a workflow also deletes its daily schedules. Built-in templates (Atlas PPC and A5 Towel) cannot be deleted.
- **Duplicate** now saves a copy at once (`<name> copy`, then `copy 2`, ...) and refreshes the list.
- Daily schedules show as cards with **Run now** and **Delete**. Run now prepares the same read-only preview as the scheduled time; nothing is saved until approval. Delete removes only your own schedule.
- New backend calls: `POST /api/delete-workflow`, `POST /api/delete-schedule`, `POST /api/run-schedule`.
- Release identifiers updated to 2.7.0. Default URL remains http://127.0.0.1:8781.

---

# V2.6.0 — Sum-by-key copy mode and old-vs-new compare

- New copy mode **Sum by key (aggregate copy)** in the operations panel. The destination is one row per match key; many filtered source rows are combined before writing. Aggregates: Sum, Highest, Lowest, Count non-blank, First row, Last row, Latest date, Earliest date. Existing formula protection, duplicate guards, blank-source policy, conditional IF and nonnegative-integer rules still apply. Appending is not available in grouped mode; unmatched source rows are reported.
- New **Compare old vs new** tab runs the current one-to-one planner and the grouped planner on the same workbooks and shows a per-cell diff (same, value differs, only old, only new). It is read-only: no file is written and no run is created.
- New template button **Load A5 Towel sum-by-key template** (`templates/a5-towel-copy.json`): `WIP A5 TOWEL*.xlsx`, sheet `WIP-2026`, header row 3 → `A5 Towel Status*.xlsx`, sheet `NOV`, header row 2; match Buyer+PO → BUYER+ORDER; sum Actual CUTTING QTY → CUT QTY, Sewing QTY → SEW QTY, Packed Qty → PACK QTY (nonnegative whole numbers). Date columns can be added per run in the UI with the Latest/Earliest aggregate. Review the preview and exceptions before approving; nothing is written until approval.
- Loading ETA now labels the compare request.
- Release identifiers updated to 2.6.0. Default URL remains http://127.0.0.1:8781. No network or AI calls were added.

---

# V2.5.1 — Windows installation path hotfix

**Recommended:** extract the ZIP directly into `C:\EAS` (or another short writable directory), then run `Setup.bat` and `Launch-Studio.bat`. Do not copy a virtual environment from an earlier installation. If Setup detects an excessively nested directory, it offers to install into `%LOCALAPPDATA%\ExcelAutomationStudio`. The installer preserves any existing Input, Workspace and settings in that target and does not move data from the extracted folder; copy your required workbooks and import saved workflows separately. Close the old Studio first. If an existing short installation has a broken environment, close Studio, rename only `.venv` to `.venv-old` (choose a different unused backup name if necessary), and run Setup again.

The setup and launcher explicitly check Pillow's native `_imaging` DLL, ReportLab, pyxlsb and (on Windows) pywin32 imports. A conservative 120-character installation-root budget leaves room for library and report paths; it is not a statement of the Windows OS path limit. No registry or system-policy changes are required. Tests are not bypassed. No workflow behavior changes. The default URL remains http://127.0.0.1:8781. Confirm the displayed release is V2.5.1. Actual Windows installation and native Excel writes still require testing.

---

# V2.5.0 — Basic English Prompt Assistant and data preview

## Quick start

1. Close the old Studio process. Extract the new release into a separate folder.
2. Run `Setup.bat`, then `Launch-Studio.bat`. Default URL: http://127.0.0.1:8781.
3. Choose the actual source and destination files and worksheets in the manual builder, or use `Load Atlas PPC template`. A browser upload makes a copy; to update the original file, select its actual approved path.
4. Expand the optional prompt assistant or click **Prompt assistant** in the sidebar. Choose **New rules** or **Modify existing rules**. Enter basic English or structured commands, one per line or sentence. Click **Interpret & preview actual data**.
5. If a field or worksheet is ambiguous, tick the intended choice and retry. Approved header synonyms may be remembered for the exact header layout. Unknown instructions are rejected rather than silently ignored.
6. Successful interpretation automatically processes a read-only preview and synchronizes the exact rules into the manual builder. It does not save the workbook. Original / filtered source and destination, matched rows, cell changes, exceptions, new rows, final worksheet and before/after views are available. The complete populated data rows are paged; formatting and formula recalculation are not simulated.
7. In the cell-change view, untick unwanted cells; use Choose rows / Choose columns / Choose new rows for group selections. Choose output checkboxes. Click **Apply selections & refresh preview**. A new immutable preview replaces the pending original, and old approval is blocked. Recheck the final result, tick the separate approval checkbox and click **Approve & execute**. No write occurs during interpretation or revision.

## Atlas template and prompt

Load Production Orders (header 3) and Sheet1 (header 2). The date header repeats, so explicitly use column BH. Example:

```text
Match by "Buyer No", "Order No", "Design no", "Design" -> "DESIGN NAME", "Product", "Size", "Colour", "Po Qty"
Guard "Order No", "Design no"
Filter source column BH = previous working day
Filter destination "CURRENT STATUS" = "RUNNING"
Keep highest "Sewing Completed (As per DPR)" -> "STITCHED QTY" nonnegative whole number
Output original
```

Basic English examples: `Match the records using ID and Product.` `Only include destination rows where Status equals RUNNING.` `Copy Qty from the source to Quantity in the destination.` `Update Quantity in the destination using Qty from the source only if the source quantity is higher.` `Show me the preview before saving.` `Save the original destination file.`

For several workbooks/sheets, first configure and save each sheet pair in the manual editor. In one prompt, use separate blocks with `Pair 1:` and `Pair 2:` on their own lines, followed by each pair's instructions. Output commands must agree. Single-pair prompts support `Use source sheet <name>` and `Use destination sheet <name>` on separate lines; the user confirms the worksheet if not already selected. Pair blocks refer to existing saved pairs, not arbitrary file paths. The parser never automatically authorizes similar header matches. Follow-up mode keeps matching/operations unless replaced, merges simple AND filters by column, and refuses unsafe advanced-filter merges. Existing exact scopes, duplicate and append policies are retained. Prompt preview pins actual files rather than silently choosing newer workbooks; re-enable automatic selection in the manual editor if needed for future runs. A prompt configures the specified pairs only; save the previous workflow before replacing it. Post-preview exclusion choices are specific to that revision, not automatically stored as reusable workflow rules.

**History & templates** saves and reloads prior successful instructions or named prompt templates. **Add phrase pattern** stores an explicitly approved exact phrase mapped to a supported command. No machine learning or AI model is involved. All of this runs locally; SQLite records prompt history for the approving user (latest 100 displayed), approved aliases, templates and phrase patterns. The assistant is intentionally not an unrestricted natural-language system. Manual controls remain necessary for advanced OR/IF, specific ranges, arbitrary field transformations and append templates not covered by the grammar.

## Release verification

See `releases/V2.6.0/TEST_RESULTS.txt` and `releases/V2.6.0/AUDIT_REPORT.md`. Initial setup needs Python/dependencies; prepare a wheelhouse for offline installation. All runtime UI assets and rule processing are local. Native Excel saving, Excel-specific exports, Windows installation and LAN deployment require real Windows tests. No production workbooks are included in the ZIP.

---

# Universal Excel Automation Studio · V2.5.0

## Explicit worksheet selection (V2.5.0)

- After selecting a workbook, all discovered worksheets are listed as checkboxes. Multi-sheet workbooks are not automatically assigned a sheet; tick one source sheet and one destination sheet. Single-sheet files load automatically. Hidden sheets are labeled; unreadable sheets are disabled.
- Selecting a worksheet loads its own headers and data. Sheet names are retained exactly, including trailing spaces. Switch sheets using the tabs or checklist; changing a configured pair's sheet clears its mappings and filters after confirmation.
- To process multiple sheets or files in one run, complete the first pair and go to Output & review. Click **Save & choose another sheet pair**. The existing workbook selections are retained but the sheet choices and mappings are reset. Choose the next sheets, configure their filters and operations, and repeat if required. Change the workbook selections for a different file pair. Review the saved sheet pairs before scanning. Each pair has its own independent header row, matching fields, filters, and mappings. No all-to-all automatic sheet pairing occurs.
- The built-in Atlas PPC template keeps its explicit saved worksheet choices. Missing saved sheets require manual correction instead of falling back to another worksheet.

## Excel-style worksheet view

1. Choose the actual source and destination files in **Files & sheets**; use an approved server-side path to save the original file.
2. Continue to **Match & filter**. Choose common matching fields. The worksheet view opens with Source / Destination buttons, worksheet tabs, Excel column letters, row numbers and actual cell values.
3. Click the dropdown arrow in any column header. Sort ascending/descending, search and tick distinct values, include blanks, or choose a date/number/text condition. Use **Apply checked values** to filter the real automation scope. Use **Clear this filter** to remove that header filter. **Clear column filters** removes only worksheet-view filters; advanced conditions remain active. The Atlas template's date and status conditions are editable in the corresponding header menus in the new built-in template.
4. Use **Choose visible columns** to jump directly to BH (Date), BI (Sewing Completed) or CI (STITCHED QTY). The grid shows up to 24 chosen columns and 50 rows per page. Sort order changes the view only; physical Excel rows are never rearranged.
5. Continue to **Choose updates** for column mappings, operation selection and optional exact row/cell restrictions. Select outputs, preview, then approve.

The grid is read-only, uses saved cell values (Excel serial dates may display numerically), and is not an exact clone of Excel formatting. The date filters interpret Excel dates correctly. Existing advanced filters are retained and intersect with grid filters. Distinct values are normalized by case and whitespace, consistent with the filter engine. Sorting separates native numbers and text, keeps blanks at the bottom, and does not sort rows on disk. Cached interactive worksheet reads are limited to two sheets and refreshed when file metadata changes; the actual preview and save checks read fresh files. A changed worksheet clears current pair mappings and filters after confirmation. Use fixed files for physical row/cell restrictions.

Launch from the newly extracted folder after Setup.bat. Default URL: **http://127.0.0.1:8781**. The former V2.3.0 port is intentionally not reused. Old saved workflows can be imported; reload the new built-in Atlas template to get its header-menu annotations.


A local browser application for configurable workbook matching, filtering, transformation and approved updates. Built for Windows desktop Excel and offline operation after setup. The package contains source code, Windows launch/install scripts, a test suite and the built-in Atlas PPC workflow. It does not include confidential input workbooks, Microsoft Excel, Python itself, a compiled EXE or a bundled dependency wheelhouse.

## Simple mode: four steps

1. **Files & sheets:** choose the source and destination. Tick one worksheet on each side in the displayed worksheet checklist, and confirm the detected header row. To correct the header, expand the header-row setting and reload columns.
2. **Match & filter:** tick suggested common-field pairs, or choose individual source/destination columns. Add filters only if necessary. Choose a header, then tick its distinct values. Search the list and keep selections across pages. Advanced matching rules are collapsed by default.
3. **Choose updates:** choose source and destination columns for each mapping, then choose the operation (Replace, Add, Keep highest, etc.). Open **Optional: select exact rows or cells** only if necessary. Tick individual physical rows or cells on either side. Choose which columns to display in the grid, jump to an Excel row number, or use Select page. Formula cells on the destination are disabled. The column mappings and selected rows/cells are enforced together by the backend.
4. **Output & review:** tick the output formats, then Preview changes. Check the exact destination path, old/new values, exceptions and any appends. Tick the review confirmation and approve to save. Existing formula cells are always protected.

Single-choice settings (such as the operation, header row, or workspace file) retain compact single-choice inputs where appropriate. A worksheet picker selects one sheet per side; add additional pairs in the optional output settings to work across multiple sheets or workbooks. Exact physical row/cell choices require fixed files, not automatic latest-file selection. If the file, sheet or header row changes, clear and reselect the scope. Row/cell choices limit the existing key-based matching and operations; they do not create arbitrary cell-to-cell copy mappings. Appending is incompatible with restricted destination scope. Use **Use all** to remove a row/cell restriction.

Load **Atlas PPC template** for the previously configured sewing update; after loading compatible files, use **Skip to output & review** if no changes are needed. Modern workbook reading remains COM-free; approved native Excel writes still require desktop Excel. The existing ETA, preview, backups, reports, and saved workflows remain available.

## Quick start (Windows)

1. Extract the ZIP to a writable folder, for example `C:\Excel-Automation-Studio`.
2. Install Python 3.10 or later (3.11 or 3.12 recommended) and Microsoft Excel desktop if not already available. Use the Python Windows installer to enable PATH / the `py` launcher.
3. Double-click `Setup.bat` for a portable installation, or `Install-Studio.bat` to copy the application to `%LOCALAPPDATA%\ExcelAutomationStudio` and create a desktop shortcut. The installer does not overwrite an existing Input or Workspace folder. Close the application before upgrading.
4. Copy your original working files into `Input` inside the folder you are actually launching. Double-click `Launch-Studio.bat` (or the desktop shortcut). The browser opens `http://127.0.0.1:8781`.
5. Leave the launcher window running. Close it to stop the server. If port 8781 is occupied, use `Launch-Studio.bat --port 8778`.

The setup installs the dependencies and runs the portable test suite. Internet is needed for initial dependency installation unless you have a matching offline wheelhouse. To prepare one, run `Download-Offline-Dependencies.bat` on a connected Windows computer using the same Python version and architecture, then transfer the package including `wheelhouse` to the offline system. After setup, the application has no CDN or cloud dependencies. Office licensing and Python installation are separate.

### Direct save versus browser upload

**Choose the actual destination file from the server-side file list or path.** That file is the one the application saves directly. Browser uploads are copies placed under `Workspace/Uploads`; a web browser cannot overwrite an arbitrary file on a user's client computer. The preview displays the exact path before approval. To operate on a company network share, copy `settings.example.json` to `settings.json`, and add administrator-approved absolute folder paths (including authorized UNC paths). For example:

```json
{"allowed_folders": ["D:/PPC/Reports", "\\\\server\\share\\PPC"]}
```

The Windows account launching the app must have permission to read source files and modify destination files. No server or share permissions are changed. Use an authorized test folder first. Never select a backup as the destination.

## V2.1.2 — historical workbook discovery fix

The V2.1.2 isolation changes remain in V2.5.0. Start the new release from its newly extracted folder and use the V2.5.0 address above. Stop only the previous Studio console with Ctrl+C. The frontend and every API response now identify and verify the release version. The launcher checks the required pinned reader and backend version.

XLSX/XLSM/XLTX/XLTM and XLSB discovery, header loading, selectable values, and preview use the actual file container to select the portable reader. Modern formats never fall back to Excel COM, even when invalid. The selected reader is displayed in the workbook panel. Legacy XLS/XLT automatic COM reading is now disabled by default; use an authorized Save As XLSX copy, or explicitly launch `Launch-Studio.bat --legacy-excel-read` if legacy COM access is needed. This is an intentional safety/default behavior change. Native approved Excel writes and verification still require desktop Excel and may encounter genuine Excel restrictions.

If a particular workbook fails: run `Diagnose-Workbook.bat`, paste its exact path (or drag the file into the console), and press Enter. The standalone read-only diagnostic identifies the container, discovers sheets, and loads headers and rows without COM. It writes `Workspace/Workbook-Diagnosis.json` without exporting workbook cell values. The web server also records failed read stages in `Workspace/Workbook-Diagnostics.jsonl` with an incident ID shown in the interface. Reports contain local paths and potentially sensitive error strings; inspect and redact them before sharing. Never disable organizational security protections.

The specific new WIP A5 TOWEL file was not supplied for testing. A WIP-style long filename regression and tests on the earlier real XLSB/XLSX files passed; this does not prove that the new file is readable. Native Windows save, legacy opt-in COM and installer remain unverified here. V2.5.0 passed a Chromium UI test with mocked API responses; full browser-to-server navigation remains unverified.

## V2.1.1 — historical upload and Excel Open failure hotfix

Close the previous launcher using Ctrl+C in its console. Extract this package and run Setup.bat / Launch-Studio.bat (or Install-Studio.bat for the existing installed copy). Verify the browser and console show V2.1.1. If the old port is occupied by an unrelated service, run `Launch-Studio.bat --port 8766` from the application folder. Do not stop unrelated services.

Normal XLSX/XLSM/XLSB worksheet discovery and preview use the portable reader, not Excel COM. Upload now checks the file container before publishing it, rejects damaged/empty/mislabeled/encrypted inputs with specific errors, preserves the extension when shortening long uploaded names, and removes rejected partial uploads. Native Excel opening now reports the exact path, read/write phase and underlying Excel error. No macros or security restrictions are enabled or bypassed. Legacy XLS/XLT still use desktop Excel. For a legacy file that Excel cannot open through automation, open it normally with authorized access and save a permitted XLSX copy for preview. Never rename the extension alone. If a genuine workbook cannot open normally, consult the file owner or IT. Native writes still require Windows Excel; test on copies first.

The exact failing file and Windows environment have not been supplied for this error, so the reported COM failure itself is not reproduced. Both previously supplied production workbooks passed HTTP upload and worksheet/header discovery with no COM; no changes were made to the originals. See HOTFIX_TEST_RESULTS.txt.

## V2.1 update — source discovery and loading ETA

The previous version could reject a source workbook because Excel advertised a huge used range. The supplied NON-WD XLSB reported 1,046,385 rows and 16,366 columns although its populated records were far smaller. V2.1 reads saved cell records without expanding that rectangle, detects worksheet names exactly (including trailing spaces), and shows a recoverable error for blank/invalid sheets or header rows. Empty header positions are labelled by physical column and are not suggested as matching keys. Numeric filter values use the same normalization as the selectable value picker.

A floating loading panel displays the current request stage, workbook name when available, elapsed time, and an approximate remaining time for the **current stage**. Initial estimates for modern Excel discovery/field loading use benchmarks of the supplied workbooks and approximate scaling by file size. Subsequent estimates use the median of up to seven successful requests in a similar size/format group in this browser. Estimates include time spent waiting for the server, are not exact progress measurements and are not a guaranteed completion time. When no estimate is available, the panel says “Estimating…”; when an estimate is exceeded, it says the server is still working. It clears on completion or error. Clearing browser local storage resets learned timings. No external service receives timing data.

To upgrade, stop the old launcher, extract this package, and run `Setup.bat` again (the new pinned `pyxlsb` dependency is required). For an existing installed copy, use `Install-Studio.bat` to update it while keeping its `Input` and `Workspace` directories. Back up your existing workflow configuration before changing installations. Do not run two copies against the same destination.

## Create a workflow

- **Copy file** duplicates the selected source workbook in its own folder with a new name. It is a plain file copy: no cells change, and the copy is verified byte for byte. Only folders that already allow workbooks are used.
- Connect the source and destination workbooks. Select a listed file, type an allowed server-side path, or upload a copy. For repeated runs, specify a folder and filename pattern under **Automatic latest file**, and select **Use latest file at every run**. Latest means greatest file modification time, not greatest date in the filename.
- Discover every worksheet, including hidden worksheets. Select the sheet and manually correct the suggested header row where needed. Review sample rows. The app uses physical column positions, not just text headers; saved configurations capture the header layout when loaded, and the Atlas template validates its required fields explicitly.
- Add matching pairs or use **Suggest common fields**. Remove any suggestions that do not belong in the key. Text matching can normalize case/whitespace or be exact. Leading zeros in text identifiers are not intentionally stripped. Approximate suggestions are review-only, never used for automatic writes.
- In **Filter selected headers and values**, add a filter on either workbook. Choose a column and select `In selected values` or `Exclude selected values`. Open the searchable picker, check the distinct values, and apply. Each page lists up to 500 distinct values with occurrence counts; selections persist across pages. For an equality filter, choose one value. You can also enter values manually. Dates in native Excel may appear as serial numbers in this picker; use the dedicated date conditions for date comparisons.
- Combine filters using nested AND/OR groups. Use number/text/date conditions, blank checks, today/yesterday, previous working day, current week/month or a custom date range. The default calendar is Monday–Saturday; change weekdays and add holidays as required.
- Add independent column operations: copy/replace, add, subtract, multiply, divide, keep highest/lowest, or fill blank only. Set blank handling per column. Optional IF groups can compare fields across the two workbooks. The engine does not execute arbitrary Python or Excel formulas supplied as conditions.
- Unmatched sources can be reported, skipped, or appended using a specifically approved existing template row. For Excel append, the application copies row formatting and formulas, clears unrelated constants, and populates matching keys plus explicit append mappings and unconditional operation fields. Conditional operations are not evaluated on new rows. Inspect required fields before approving. Appended export rows show mapped values, not newly calculated Excel formula results.
- Tick **Move / cut** to clear the source cells after a successful copy. It needs **Update original** and is not available in sum by key mode. The source file gets its own backup, the destination is written first, and the source cells are cleared in the same approved run. Source formula cells are never cleared.
- Select the destination output columns and click **Add / update sheet pair**. Clear the editor to configure another sheet pair. Multiple sources and destinations can be queued. Pairs with overlapping destination cells are rejected; append operations targeting the same sheet from multiple pairs must be consolidated. Per-pair exported tables are independent results, not a combined join across all sources.
- Select output formats and click **Scan & preview**. The preview shows the exact file paths, selected date, matched rows, proposed cell changes, append rows and exceptions. Review all pages or download the CSV/JSON preview. Nothing is written to the original before approval.
- Check the confirmation box and click **Approve & execute**. The app rechecks file hashes and the approval date, creates a backup before each original modification, saves the original, and reopens it to verify written cells. It reports a failure or partial save instead of claiming success. Exports are created from the approved preview.

### Output options

| Output | Behavior |
|---|---|
| Update original | Same file path and worksheet, selected cell replacements / append only |
| New worksheet | New results tab within destination; choose a unique name. With **New sheet holds the source rows as they are**, the tab receives the filtered source rows instead of the results |
| New Excel workbook | New XLSX table in run report folder |
| CSV | UTF-8 BOM CSV, selected output columns |
| JSON | Selected columns and data rows |
| PDF table | A4 landscape report, wide tables split into column bands |
| PDF full worksheet | Excel native PDF export of a processed temporary workbook copy, using its print settings |
| PDF custom | Configurable title and selected output fields; same table layout, not a drag-and-drop report designer |

The report contains matched and appended rows, including matched rows that did not change. Exceptions are separate. The PDF table uses standard ReportLab fonts; complex scripts such as Tamil may need additional font support. PDF full worksheet uses native Excel rendering.

## Atlas PPC — Overall Meeting (built-in template)

Select **Load Atlas PPC template**. It finds the latest `NON-WD*.xlsb` and `OVER ALL MEETING*.xlsx` in `Input`. You can change the paths and patterns. This template retains the previously confirmed V1.5 business logic:

- Source sheet `Production Orders ` (note trailing space), header row 3. Destination `Sheet1`, header row 2.
- Match eight fields K–R: Buyer No, Order No, Design No, Design/Design Name, Product, Size, Colour, PO Qty.
- Source column BH (`Date`): strictly previous working day. Monday through Saturday, skip Sunday. No automatic fallback to older dates. If run on 9 December 2026, filter 8 December 2026. Running on Monday selects Saturday unless configured as a holiday.
- Destination column B (`CURRENT STATUS`): RUNNING only. Source status is ignored. Location is not mandatory.
- Source BI (`Sewing Completed (As per DPR)`) → destination CI (`STITCHED QTY`). Keep highest, retain existing value for blank source, require nonnegative whole-number source quantity. No cumulative double addition.
- Flag duplicate Order No + Design No even when the eight-field key distinguishes product or size. Protect formula cells. Unmatched records reported, not auto-appended until you configure an approved row template and append mappings.
- Output directly into the original destination; preview and approval required. If the source files contain only an older date than the current previous working day, zero updates is correct.

The template was checked against both actual supplied workbooks, including a read-only historical preview for 9 December 2026 (DPR 8 December): 23 date-filtered source records and exactly 10 expected cell updates. No original workbook was modified. Native COM saving was not performed in the Linux test environment.

## History, backups and restore

`Workspace/Reports/<run-id>/` contains preview.json, per-pair changes/exceptions/appends CSV, requested outputs, receipt.json, verified-cells.csv. `Workspace/Backups/<run-id>/` contains original files and a hash manifest. `Workspace/studio.db` stores saved workflows, execution history, schedules and arithmetic event fingerprints. Keep these together. **Run history → Restore backup** restores only when the current destination still exactly matches the verified post-save hash. If a subsequent edit exists, restore is blocked. Manually recover from the backup only after checking later changes and closing the workbook. Multi-file updates are sequential, not an atomic distributed transaction; failures may leave earlier workbooks updated. The receipt and backups identify them. If interrupted while executing, inspect before retrying. Arithmetic replay protection is a best-effort fingerprint based on source-row contents, key, target and operation; it is not a substitute for a unique production event ID.

## Saved workflows and scheduling

Save, load, edit, duplicate, import and export JSON configurations. Schedule a daily time for a saved workflow on the Saved workflows tab. The server must be running; a missed time is picked up later the same day. Schedules generate previews only, never bypass the always-required approval. Open a pending preview in Run history. An old-day or stale-file preview must be regenerated.

## Single user and office LAN (optional)

Default binding is loopback only. The local mode is intended for one trusted Windows user. For a shared office workspace, have IT provision a trusted TLS certificate/key, restricted firewall rule and approved folders. Generate individual credentials with:

```
.venv\Scripts\python.exe configure_lan.py operator1 --certificate C:\certs\server.crt --key C:\certs\server.key --bind 192.168.1.10
.venv\Scripts\python.exe configure_lan.py operator2
Launch-Studio.bat --lan-config lan.json
```

Use the actual approved server LAN IP and certificate hostname; do not expose the app to the public internet. Users share files and saved workflows; previews and run history are associated with the approving user. Writes are serialized in one server process. There is no role-based authorization by department, no high availability and no independent security review. LAN mode must be tested and authorized by office IT before use. Do not run multiple server instances against the same Workspace. Excel COM must run in an interactive Windows desktop user session; don't install it as an unattended Windows service.

## Input formats and practical limits

Native Excel: `.xlsx`, `.xlsm`, `.xlsb`, `.xls`; `.xlt`, `.xltx`, `.xltm` as read-only templates. CSV: UTF-8 / UTF-8 BOM, comma-delimited. Excel add-in formats, OpenDocument, password-protected workbooks, and arbitrary legacy text encodings are not promised. Modern Excel formats (.xlsx, .xlsm, .xltx, .xltm and .xlsb) support portable, read-only inspection and previews using saved values; no live Excel recalculation occurs during preview. Desktop Excel on Windows is required for explicitly opted-in legacy .xls/.xlt reading, native Excel writes, new Excel workbook output and full-sheet PDF. CSV preview, direct save, JSON/CSV and table PDF export work on other platforms. Save and recalculate formula-dependent source workbooks in Excel first; unavailable formula caches are treated as errors. VBA macros and external link updates are disabled when opening; existing workbook formulas are protected at target cells, but workbook recalculation can change displayed formula results. Advanced workbook features, protection, merged ranges and unusual formats need live Excel testing. The portable reader ignores inflated worksheet dimensions and applies a 5-million-cell safety limit to the actual number of populated row records times their maximum column width. Legacy Excel COM (only with `--legacy-excel-read`) uses a last-content search rather than UsedRange for discovery; very large genuine ranges can still require splitting. Header suggestions use the first 25 physical rows; manually select a later header row if needed. Uploads above 200 MB and workflows above 30 sheet pairs are rejected. No email/n8n integration yet.

## Testing

```
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.venv\Scripts\python.exe tests\smoke_http.py
.venv\Scripts\python.exe tests\smoke_windows_excel.py
```

The native Windows smoke script creates synthetic temporary workbooks and tests XLSB reading, direct XLSX saving, formula protection, a new worksheet and native exports. Run it on Windows before trying production workbooks. The optional full live-browser smoke script requires Playwright and Chromium; it was not executed successfully in this environment. Mocked Chromium UI tests passed. See `releases/V2.6.0/TEST_RESULTS.txt`. The 88 Python regression/rule tests, 25 prompt parser tests, ETA logic checks, HTTP integration test, mocked Chromium interface tests and read-only actual-workbook audits passed here; native Excel COM, Windows installer and LAN deployment remain untested here. First use copies of the actual production workbooks.

## Source layout

- `studio.py`: local HTTP backend, SQLite, file selection, previews, approval, history, backups, scheduling and optional authenticated TLS LAN mode.
- `engine.py`: pure configurable matching, filtering, operations, date logic, append planning.
- `workbooks.py`: Portable reader integration, Windows Excel COM and CSV adapters, native updates, output exports.
- `portable.py`: Sparse saved-value XLSB/OOXML reader; no source-file writes.
- `web/eta.js`: Stage-specific timing estimates, elapsed time and learned local browser history.
- `web/`: offline HTML/CSS/JavaScript frontend (no npm build required).
- `templates/atlas-ppc.json`: built-in PPC configuration.
- `Examples/`: safe sample CSV files; copy into Input to try the UI.
- `Setup.bat`, `Launch-Studio.bat`, `Install-Studio.bat`: setup, launch, per-user script installer.
