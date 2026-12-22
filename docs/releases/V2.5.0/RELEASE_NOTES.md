# V2.5.0 — Basic English, clarification and actual preview

- Optional plain-English and structured instruction parser; no AI or external API. Supported sentence patterns, explicit field choices, layout-scoped approved synonyms, exact phrase patterns and named templates.
- New-rule and follow-up modes. Multiple existing sheet-pair blocks in one prompt; explicit worksheet choice for a single selected pair.
- Automatic read-only processing, rules synchronized to manual editor. Separate page and collapsible panel use the same prompt state.
- Original, filtered, matched and final data snapshots; before/after comparison, changed-cell highlighting, exception and append views.
- Row, column and cell exclusion, selectable output formats; revised pending plan supersedes the original before separate approval. Stale files/dates, out-of-plan selections, duplicate approvals and formula overwrites remain blocked.
- Existing portable XLSX/XLSB discovery, Excel-style filter UI, ETA, saved workflows, approval, backup and restore retained. Default port 8781.

Limits: deterministic grammar (not arbitrary English); multiple-pair prompts require preconfigured pairs. Similar names require user approval; no automated guessing. Preview uses saved formula values and does not reproduce full formatting or calculate new formulas. Native Windows Excel saving and installer/LAN deployment remain untested here. Browser UI tested with mocked API and HTTP server tested separately. First run on workbook copies.
