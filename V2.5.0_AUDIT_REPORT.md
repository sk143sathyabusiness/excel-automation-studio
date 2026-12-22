# V2.5.0 functional and workflow audit

## Verified
- 88 unique Python tests: previous 79 plus nine revision/snapshot/library tests.
- 25 Node prompt-parser tests including explicit commands, plain English, missing/ambiguous fields, approved aliases, phrase patterns, follow-up merging, policy directives, unsupported-instruction rejection.
- Existing ETA unit checks.
- HTTP end-to-end: upload, discover, header/value/row/grid APIs, snapshot previews, revised selection, superseded preview rejection, prompt-library persistence, approval, direct CSV write, CSV/JSON/PDF export, verified restoration.
- Chromium mocked-API UI: guided builder, Excel header filtering/sorting, multiple worksheets and pairs, prompt ambiguity selection, automatic preview, manual sync, selective revision, multiple-pair prompt blocks, no automatic approval.
- Historical actual-workbook audit: 9 Dec 2026 run -> 8 Dec DPR -> 23 filtered source rows -> 10 exact CI updates. 5,304 populated destination data records available in final snapshot (includes non-order rows). Original workbook hashes unchanged. Snapshot planning and reading measured 13.37 seconds in this environment; not a Windows performance guarantee.

## Safety and implementation decisions
- No AI model, network inference, runtime CDN or prompt code execution. Prompt parsing occurs in browser; data processing/validation occurs locally in Python.
- An ambiguous field is never silently accepted; checkbox choice resolves it. Remembered aliases are scoped to exact field layout. Unsupported commands fail without workbook modification.
- Preview captures compressed saved-value snapshots. Revision removes existing changes only; it cannot inject cells or bypass formulas. Source and destination hashes checked before revision and approval. Superseded runs cannot be approved. Export is based on the revised plan.
- Basic-English follow-ups replace filters on explicitly named columns and replace operations on target columns; complex merges fail. Prompt previews pin selected paths. Multiple workbook blocks reference existing manually configured sheet pairs. New rules retain other pair settings (scope, append and duplicate policies); check manual builder before approval.
- Final preview includes populated rows, not blank entire Excel grid; formula values are cached and formula recalculation, merged cells and formatting are not simulated. Appended formula-derived values are not computed in preview.

## Not verified / limitations
- Native Windows COM save/reopen, Excel-specific exports, Windows installer, real LAN deployment, protected/encrypted files, every possible legacy Excel format. Prior WIP workbook was never supplied. No universal compatibility certification.
- Chromium tests use mocked API, while actual HTTP workflow tests run separately; full live browser-to-server graphical navigation was not verified. Node and Playwright are optional developer test tools; not runtime dependencies.
- The prompt assistant cannot understand arbitrary natural language without AI. Manual builder handles advanced conditions. Test first with copies; restore if needed.
- No confidential production workbook, generated preview snapshot, local database or test user history is included in the released ZIP.
