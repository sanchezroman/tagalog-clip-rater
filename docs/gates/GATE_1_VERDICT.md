# GATE 1 — Contract review verdict

- Date: 2026-12-30
- Reviewer: Claude Code (Opus), CLI from project root (`--add-dir`, plan mode) because the Hermes MCP server is sandboxed to `C:\Windows\System32`.
- Reviewed: PLAN §2–§3, `rubric.example.json`, `rubric.json`, `rater/*.py`, `app.py`, `tests/*.py`, `tests/parity_cases.json`.
- Reviewer's own test run: `Ran 66 tests ... OK`.
- Verdict: **PASS WITH CORRECTIONS**.

## Findings and triage

1. Accepted — `stats.started` counted stale/invalid entries and `/api/state` shipped them unfiltered. Fixed in `build_state`: only entries valid for current rubric criteria are returned; `started` counts only those. Tests: `test_state_filters_stale_and_invalid_entries`.
2. Accepted — validation branches untested (empty/long definition, wrong version, criteria count, non-object top level, API `reason is too long`). Tests added in `test_rubric.py` and `test_server.py`.
3. Accepted — corrupt warning not proven to reach `/api/state`, and dropped on a save before a load. Store now keeps the warning sticky per instance; tests `test_corrupt_progress_warning_reaches_state`, `test_corrupt_warning_survives_a_save`.
4. Accepted — multi-range 416 test added (`test_multi_range_is_416`). Aborted-connection path remains untested; it is a best-effort catch around socket writes, not a behaviour contract.
5. Accepted — `_drain_body` closes connection for >1 MB bodies; `do_DELETE` now drains before responding.
6. Accepted — `_backup_corrupt` retries `os.replace` on `PermissionError` (3 retries, 0.05 s).
7. Accepted — tests no longer read the user-editable `rubric.json`: `tests/helpers.py` copies `rubric.example.json` to both names; `test_report.py` loads the example; `test_rubric.py` tests a temp copy. Acceptance item 9 (user edits rubric) cannot break the suite.
8. Accepted — wording/CSS tidy-ups: rubric-wording message matches PLAN §2.2 (singular/plural), `helpers.make_env` also returns `base_url`, HTML `.reason` selector fixed, parity cases include an empty case and definitions, unused import removed.
9. Accepted — `report.py`/`server.py` confirmed to filter on `entry_ok`; `POST /api/export` is not built until Task 11 (no `do_POST` yet), as planned.

Re-run after fixes: `python -m unittest discover -s tests -v` → **75 tests, OK**.
