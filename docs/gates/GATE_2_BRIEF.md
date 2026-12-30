# GATE 2 — final review and acceptance

You are an independent reviewer. Do not modify files. Read the artifacts and answer the checklist with evidence (`file:line`, test name, or a command you ran). The app is small; read all of it.

Project root: `C:\Users\nicol\tagalog-clip-rater`

Read in full:
- `C:\Users\nicol\tagalog-clip-rater\docs\PLAN.md` (§1–§5, §7)
- `C:\Users\nicol\tagalog-clip-rater\README.md`
- `C:\Users\nicol\tagalog-clip-rater\docs\PROGRESS.md`
- `C:\Users\nicol\tagalog-clip-rater\docs\gates\GATE_1_VERDICT.md`
- `C:\Users\nicol\tagalog-clip-rater\rubric.json` and `rubric.example.json`
- `C:\Users\nicol\tagalog-clip-rater\app.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\rubric.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\store.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\report.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\server.py`
- `C:\Users\nicol\tagalog-clip-rater\web\index.html`
- `C:\Users\nicol\tagalog-clip-rater\web\style.css`
- `C:\Users\nicol\tagalog-clip-rater\web\app.mjs`
- `C:\Users\nicol\tagalog-clip-rater\web\core.mjs`
- `C:\Users\nicol\tagalog-clip-rater\tests\helpers.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_rubric.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_store.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_report.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_server.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_core.mjs`
- `C:\Users\nicol\tagalog-clip-rater\tests\parity_cases.json`
- The generated report files in `C:\Users\nicol\tagalog-clip-rater\exports\` (`report_*.csv` and `report_*.html`)

You may run from the project root:
- `python -m unittest discover -s tests -v`
- `node --test tests/test_core.mjs`
Python 3.11 stdlib only. Do not start a browser or modify anything.

The user's v1 requirements:
1. Load one or more audio clips (wav, mp3, m4a) from a folder.
2. Play each clip with play, pause and replay.
3. Score each clip 1–5 on the user's own rubric: Naturalness, Clarity, Pronunciation, Fluency. Show the user's short definition for each score level next to the slider.
4. Require a one-line written reason for each score.
5. Save progress automatically so the user can close and come back.
6. Export a clean report (CSV and a simple PDF or HTML page) with clip name, scores, reasons, and an average per clip.
Rules: no AI scoring in v1; the rubric lives in an editable JSON file in the user's own words; no company rubric, guidelines or project names; simple, offline on Windows, one command to start. v1 ships plain starter rubric wording by design, with a banner until the owner edits `rubric.json`; the README instructs the owner to replace it.

Checklist — answer each with evidence:
1. Requirement 1: clip discovery, extensions, sorting, empty/missing folder, `--clips`; is there any path traversal or arbitrary file read via `/api/audio/<id>` or `/audio` ids?
2. Requirement 2: play/pause/replay wiring in `web/app.mjs`, the audio element, Range handling in `rater/server.py`; any bug with clip switching, play() rejection, or ended state?
3. Requirement 3: rubric-driven cards (no hardcoded criteria), slider 1–5, all five definitions shown, active level; does editing `rubric.json` work without code changes; does `starter_wording` banner clear when one word changes?
4. Requirement 4: is a score impossible to save without a non-empty reason at store, API and UI? Clearing a reason removes the saved score? One-line enforcement and 200-char limit? Any bypass (e.g. direct PUT with empty reason, DELETE not needed)?
5. Requirement 5: autosave debounce/flush, queue ordering (latest wins, one in flight), retry on failure, restore on reload, persistence across server restart, per-folder progress, corrupt-file backup. Any path that loses a saved score or overwrites newer with older?
6. Requirement 6: export includes clips with at least one score, partial clips blank average + Complete No, excluded clips counted, CSV BOM and columns, HTML self-contained and escaped, printable, average formula; `POST /api/export` status codes and `/exports/` whitelist.
7. Rules: no AI calls, no outbound network, no third-party imports, no accounts, one command (`python app.py`), Windows-friendly (no bash-only assumptions), no company rubric/guideline/project name in source, tests, rubric, README or exports (run greps; report actual hits). Also check the HTML report has no external asset/script references.
8. Tests: run both suites; do the tests assert named behaviour (not just status codes)? Flag any test that would pass with the feature removed, and any requirement not covered. Do tests depend on the owner's editable `rubric.json`?
9. Docs: does README match the implemented behaviour (env/clips/progress path/rubric ids/export partial rule/tests/Node optional)? List any mismatch.
10. Extras: flag anything in v1 that is not needed for the six requirements, and anything in PLAN §7 that leaked into v1.

End with: overall verdict (PASS / PASS WITH CORRECTIONS / REVISE), then a numbered list of findings ranked by severity, each with `file:line` or test name and a concrete fix. Reply with specific findings and concise next steps. Do not rewrite whole files.
