# V2.7.0 — Workflow and schedule management

- Saved workflows now have a **Delete** button. Deleting a workflow also deletes
  its daily schedules. The two built-in templates (Atlas PPC and A5 Towel) cannot
  be deleted.
- **Duplicate** now saves a copy right away (`<name> copy`, then `copy 2`, ...)
  and refreshes the list. Before, it only loaded the copy into the editor.
- Daily schedules now show as cards with **Run now** and **Delete** buttons.
  Run now prepares the same read-only preview as the scheduled time; nothing is
  saved until you approve it. Delete removes only your own schedule.
- New backend calls: `POST /api/delete-workflow`, `POST /api/delete-schedule`,
  `POST /api/run-schedule`. All require the session token; delete calls check
  ownership for schedules and block built-in templates.
- Release identifiers updated to 2.7.0. Default URL remains
  http://127.0.0.1:8781. No network or AI calls were added.
