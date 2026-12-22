# V2.7.0 Audit Report — workflow and schedule management

## Changed code

- `studio.py`:
  - `BUILTIN_WORKFLOWS` blocks delete of the two seeded templates.
  - `workflow_delete(name)` removes one saved workflow and its schedules.
  - `schedule_delete(name, owner)` removes only the caller's schedule.
  - `schedule_run(name, owner)` creates a normal read-only preview for a saved
    schedule's workflow (same path as the scheduled loop, `scheduled=True`).
  - Routes `POST /api/delete-workflow`, `/api/delete-schedule`, `/api/run-schedule`
    sit inside the existing token check and error handler.
- `web/app.js`: `loadWorkflows()` adds Delete (not for built-in templates),
  Duplicate now saves a unique copy, schedule list shows Run now and Delete.
- Version 2.7.0 in `studio.py`, `web/app.js`, `web/index.html`,
  `Launch-Studio.bat`, `diagnose_workbook.py`.

## Safety review

- No preview/approval behavior changed. Run now calls `preview` only; it writes
  nothing to a workbook and needs separate approval.
- Delete routes require the CSRF token; schedule actions check the owner.
- Built-in templates stay protected.
- No new network, AI or file access.

## Verification

- 130 Python tests pass; frontend checks and HTTP smoke pass.
- The live-browser click of the new buttons was not verified (browser tool
  unavailable). Backend routes covered by the integration test.
