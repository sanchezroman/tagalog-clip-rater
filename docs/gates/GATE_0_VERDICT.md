# GATE 0 — Plan review verdict

- Date: 2026-12-30
- Reviewer: Claude Code (Opus), invoked via `claude -p ... --add-dir <project> --permission-mode plan` from the project root. The Hermes MCP server was sandboxed to `C:\Windows\System32` and could not read the project; the MCP path was tried twice and refused. The CLI path was used as the plan's §6 fallback.
- Reviewed: `docs/PLAN.md` against the six requirements, four rules and four deliverables.
- Verdict: **PASS WITH CORRECTIONS**.

## Accepted and applied

1. Export un-gated from completeness: rows include any clip with at least one saved score, blank average for partial clips, `Complete` Yes/No column, 409 only when nothing is scored. `stats.started` added; `size` and `rated` removed.
2. Rubric wording made enforceable: `rubric.example.json` copied to `rubric.json` on first run; `/api/state` exposes `starter_wording`; non-dismissible banner while the definitions still match the example.
3. Range trimmed: drop suffix and multi-range handling; keep 200, 206 for `bytes=start-end` / `bytes=start-`, and 416. 416 kept because it is three lines and one test.
4. Explicit MIME map for static files and audio (no `mimetypes.guess_type` on Windows).
5. Aborted media connections caught quietly.
6. Every `audio.play()` call ends in `.catch()`.
7. Atomic write now fsyncs the temp file and retries `os.replace` on `PermissionError` up to 3 times.
8. Progress is per clips folder: `data/progress-<sha1(normcase(abspath(clips_dir)))[:8]>.json`, with `clips_dir` recorded.
9. Whole load→mutate→write under the store lock, plus an 8-thread store test.
10. Per-entry `rubric_hash`; `/api/state` warns when saved scores used different wording.
11. Frontend tasks have numbered browser scripts with screenshots logged in PROGRESS.
12. Added positive `Origin: http://127.0.0.1:<port>` test; DELETE pinned to no required Content-Type.
13. Clip list shape `{id, name}` defined in §2.2 before Task 3; shared `tests/parity_cases.json` for Python and Node.
14. Split old Task 12 into Task 12 (README/edge states) and Task 13 (polish/acceptance); GATE 2 is Task 14.
15. GATE 1 checklist scoped to §2, requires `file:line` or test name per item, names the corrupt-file experiment and the greps, and fails if unanswered.
16. README notes Node is test-only; port-in-use behavior has a test.
17. `docs/PLAN.md` GATE 0 status updated; plan copied to `.hermes/plans/`.

## Declined

- CSV formula-injection prefixing for reasons starting with `=`/`+`/`-`/`@`: declined for v1. Single local rater, no untrusted input, and prefixing would alter the user's text. Revisit if reports ever take third-party input.

## Verified claims

- Clips folder is non-recursive and one folder per progress file, so filename-key collisions cannot occur across folders.
- "Reason required" is enforced in three layers (store, API, UI) per the plan text; Gate 1 will check the code.
- The plan has no third-party runtime dependency; Node is test-only.
