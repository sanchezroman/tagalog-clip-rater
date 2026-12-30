# GATE 2 — Final review verdict

- Date: 2026-12-30
- Reviewer: Claude Code (Opus), CLI from project root (`--add-dir`, plan mode). The CLI command hit the 420 s terminal timeout after the reviewer had written its fix plan; the verdict and fixes were read from `C:\Users\nicol\.claude\plans\read-c-users-nicol-tagalog-cli-cheeky-mochi-of-ce560001-6109-4e86-9142-bf519cf6457c.md`.
- Reviewed: all v1 code, tests, README, PLAN, generated CSV/HTML in `exports/`; the reviewer ran `python -m unittest discover -s tests -v` (80 tests) and `node --test tests/test_core.mjs` (5 tests), both pass.
- Verdict: **PASS WITH CORRECTIONS**. All six requirements implemented; rules hold; three defects to fix before rating; rest nits.

## Findings and triage

1. **Accepted — score 3 unreachable in one click on an unscored card.** Slider was parked at 3 and only `input` committed, so clicking the midpoint fired nothing. Fixed: `pointerup` (and arrow/Home/End/Page keys) commits the current value when `entry.score == null`. Verified in headless Chrome: pointer-up on an unscored slider yields `3 / 5`, level-3 highlight, `Reason required`.
2. **Accepted — Refresh could discard un-flushed edits.** `flushQueue` returned immediately while already flushing, then `loadState` cleared pending and drafts. Fixed: `flushQueue` now returns one shared `flushPromise` that resolves when the queue drains; Refresh only calls `loadState` when `pending.size === 0` (a failed save keeps edits and retries). Verified in headless Chrome: type reason + click Refresh inside the debounce → reason retained, badge `1/4`, header `Saved HH:MM:SS`.
3. **Accepted — save queue had no automated coverage.** Extracted `decideChange`, `queueKey`, `setPending`, `takeNextPending` into `web/core.mjs`, used by `app.mjs`; added Node tests for put/delete/none and latest-wins collapse. Node suite now 7 tests.
4. **Accepted — `pagehide` keepalive sent only the first pending change.** Keepalive path now dispatches every pending change concurrently (`Promise.all`), not one at a time.
5. **Accepted — README gaps.** Added criteria count/id/name constraints and the `--no-browser` bullet.
6. **Accepted — nits.** `EXPORT_RE` uses `\Z`; README/PLAN §3 clearing-reason behaviour aligned (saved score removed, card shows `Reason required`, reload shows `Not scored`); added 2-criterion rubric tests in report and server suites; removed unused `.card-status.saved` CSS.

## Verification after fixes

- `python -m unittest discover -s tests -v` → **82 tests, OK**.
- `node --test tests/test_core.mjs` → **7 tests, pass**.
- Headless Chrome on fresh folders: save/reload/clear/no-reason/all-four (0 errors), export (2 included, 1 skipped, CSV+HTML 200), pointer-up score 3 and refresh-during-save (0 errors).
