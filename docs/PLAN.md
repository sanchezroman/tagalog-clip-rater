# Tagalog Clip Rater v1 — Implementation Plan

> **For Hermes (implementer):** work task by task, in order. After every task run the Test command and do not start the next task until it passes. Use the `external-review-gates` skill at GATE 1 and GATE 2. Do not add dependencies, outbound network calls, AI scoring, accounts, or extra fields that are not in this plan. Log one line per task in `docs/PROGRESS.md`.

**Goal:** a local Windows app where one rater listens to Tagalog speech clips, scores each on four criteria (1–5) with a required one-line reason, resumes automatically after closing, and exports CSV plus a printable HTML report.

**Project root:** `C:\Users\nicol\tagalog-clip-rater`

**Stack (why, in two lines):** Python 3.11 standard library serves a local page: zero installs, no dependencies, fully offline, and Python is already on the machine. The browser gives native wav/mp3/m4a playback, a real audio element with pause/replay, and print-to-PDF for the HTML report. (Node 22 is used only for the JS unit tests; the app itself needs only Python.)

**Claude MCP role:** an independent reviewer at GATE 1 and GATE 2 only. It never writes app code and is not part of the app. No AI touches scoring.

**GATE 0 status:** plan reviewed by Claude Code on 2026-12-30, verdict PASS WITH CORRECTIONS; the corrections are applied in this version (see `docs\PROGRESS.md`).

**Assumptions (correct these before building if wrong):**
- "A reason for each score" is read literally: each criterion score needs its own one-line reason.
- `rubric.example.json` ships with plain starter wording written for this project; first run copies it to `rubric.json`, and the UI shows a banner until the definitions differ from the example. The user replaces the wording with their own before rating. No external rubric is used.
- Export includes every clip that has at least one saved score; incomplete clips keep their scored cells, show blank average, and are marked `No` in the `Complete` column.
- V1 reads the top level of one clips folder, not subfolders.

---

## 1. Folder structure

```
C:\Users\nicol\tagalog-clip-rater\
├─ app.py                  CLI entry: python app.py [--clips DIR] [--port 8765] [--no-browser]
├─ start.bat               optional double-click launcher (runs python app.py)
├─ rubric.example.json     shipped template; first run copies it to rubric.json
├─ rubric.json             the editable rubric, in the user's own words
├─ README.md               what it is, how to run, how to edit the rubric
├─ .gitignore
├─ clips\                  audio files live here by default (*.wav, *.mp3, *.m4a)
├─ data\                   progress-<hash8>.json per clips folder, created automatically
├─ exports\                report_YYYYMMDD-HHMMSS.csv / .html created on export
├─ rater\
│  ├─ __init__.py
│  ├─ rubric.py            load_rubric(), validate_rubric(), rubric_hash(), RubricError
│  ├─ store.py             ProgressStore: load, set_score, clear_score, atomic save
│  ├─ report.py            build_rows, write_csv, write_html, export_reports
│  └─ server.py            RoutingHandler, RaterContext, serve()
├─ web\
│  ├─ index.html
│  ├─ style.css
│  ├─ core.mjs             pure helpers, imported by app.mjs and tested by Node
│  └─ app.mjs              DOM, audio, autosave
├─ tests\
│  ├─ helpers.py           temp dirs, sample wav maker, test server starter
│  ├─ parity_cases.json    shared completeness/average cases used by Python and Node
│  ├─ test_rubric.py
│  ├─ test_store.py
│  ├─ test_report.py
│  ├─ test_server.py
│  └─ test_core.mjs        Node built-in test runner
├─ docs\
│  ├─ PLAN.md              this file
│  ├─ PROGRESS.md          one short entry per task + gate verdicts
│  └─ gates\
│     ├─ GATE_0_BRIEF.md   plan review (done)
│     ├─ GATE_1_BRIEF.md
│     └─ GATE_2_BRIEF.md
└─ .hermes\plans\          copy of this plan
```

No `requirements.txt`: there are no third-party Python packages. No root `package.json`: Node is only used to run `tests/test_core.mjs`.

---

## 2. Data model

### 2.1 `rubric.example.json` and `rubric.json`

`rubric.example.json` is the shipped template. On first run (if `rubric.json` is missing), the server copies the example to `rubric.json`. `rubric.json` is the only rubric source; the app never hardcodes criteria or definitions and renders whatever valid JSON is in it. Ids are stable keys used in `progress-*.json`.

```json
{
  "version": 1,
  "criteria": [
    {
      "id": "naturalness",
      "name": "Naturalness",
      "definitions": {
        "1": "Sounds synthetic or awkward; hard to listen to.",
        "2": "Noticeably robotic or stiff in several places.",
        "3": "Mostly natural, with some stiff or odd moments.",
        "4": "Natural, with only a few minor awkward spots.",
        "5": "Fully natural, like ordinary Tagalog speech."
      }
    },
    {
      "id": "clarity",
      "name": "Clarity",
      "definitions": {
        "1": "Very hard to understand; much of it is unclear.",
        "2": "Understandable with effort; several parts unclear.",
        "3": "Mostly clear, though some words need a replay.",
        "4": "Clear throughout, with only small unclear spots.",
        "5": "Every word is crisp and easy to follow."
      }
    },
    {
      "id": "pronunciation",
      "name": "Pronunciation",
      "definitions": {
        "1": "Many words or sounds are pronounced wrongly.",
        "2": "Frequent pronunciation errors that distract.",
        "3": "Some errors, but the meaning stays clear.",
        "4": "Mostly correct, with a few small slips.",
        "5": "All words pronounced correctly and consistently."
      }
    },
    {
      "id": "fluency",
      "name": "Fluency",
      "definitions": {
        "1": "Very choppy; long pauses break the flow.",
        "2": "Frequent pauses or restarts interrupt the speech.",
        "3": "Fairly smooth, with some hesitation.",
        "4": "Smooth, with only occasional small hesitations.",
        "5": "Flows smoothly from start to finish."
      }
    }
  ]
}
```

The wording above is plain starter text written for this project; no external rubric, guideline or company name appears in the file or the app.
`starter_wording` in `/api/state` is `true` when every criterion id, name and five definitions in `rubric.json` matches `rubric.example.json` after trimming. While true, the page shows a non-dismissible banner: `Starter rubric wording is still in place. Edit rubric.json to put the definitions in your own words.` The banner disappears once any wording differs (or the example file is gone).

**Validation rules (`rubric.py`):**
- File parses as a JSON object; `version` is `1`; `criteria` is a list of 1–8 items.
- Each criterion: `id` matches `^[a-z0-9_]{1,32}$` and is unique; `name` is a non-empty string ≤ 40 chars; `definitions` is an object with exactly keys `"1"`..`"5"`, each a non-empty string ≤ 200 chars after strip.
- Any violation raises `RubricError` with the exact JSON path, e.g. `criterion 2 (clarity): definitions["3"] is empty`.
- Extra top-level or criterion keys are ignored (forward-compatible); missing required keys are errors.
- `rubric_hash(criterion) -> str` returns the first 12 hex chars of sha256 over `id`, `name` and `"1".."5"` definitions, each stripped, joined by `\0`.

### 2.2 `data/progress-<hash8>.json`

Written only by the server. One entry per (clip, criterion) and only when a score **and** a non-empty reason exist.

- File path: `data\progress-<hash8>.json` where `<hash8>` = first 8 hex chars of sha1 of `os.path.normcase(os.path.abspath(clips_dir))`. Different clips folders get separate progress files; the file also records `clips_dir`.
- Clip listing shape (used by `list_clips`, `build_rows` and `/api/state`): a list of `{"id": "<filename>", "name": "<filename>"}` sorted by `name.casefold()`, top level only, extensions `.wav/.mp3/.m4a` case-insensitive. No `size` field.
- `clip_id` = filename inside one folder; unique in v1 because subfolders are not read.

```json
{
  "version": 1,
  "clips_dir": "C:\\Users\\nicol\\tagalog-clip-rater\\clips",
  "updated_at": "2026-12-30T09:00:00+08:00",
  "clips": {
    "clip 01.wav": {
      "naturalness": {
        "score": 4,
        "reason": "Sounds close to ordinary Tagalog speech.",
        "rubric_hash": "3f9a1c2b7d40",
        "updated_at": "2026-12-30T09:00:00+08:00"
      }
    }
  }
}
```

- Score: integer 1–5 (bools rejected). Reason: string, trimmed, internal whitespace/newlines collapsed to single spaces, 1–200 chars.
- `set_score(clip_id, criterion_id, score, reason, rubric_hash="")` upserts; `clear_score(clip_id, criterion_id)` removes one entry and drops an empty clip object. The whole load→mutate→write cycle runs inside one `threading.Lock`.
- Saves are atomic: write `progress.json.tmp` in the same data folder, `flush()` + `os.fsync()`, close, then `os.replace` onto the real file. On Windows `os.replace` can raise `PermissionError` when a scanner holds the file: retry up to 3 times with 0.05 s sleep, then re-raise. `updated_at` is local ISO-8601 seconds. JSON written with `ensure_ascii=False`, `indent=2`.
- On load: missing file → `{"version":1,"clips_dir":<path>,"clips":{}}`. Unparseable JSON, wrong `version`, or `clips` not an object → rename to `progress.corrupt-YYYYmmdd-HHMMSS.json`, start empty, and expose a `warning` string in `/api/state`.
- Completeness (computed, never stored): every criterion in the current rubric has an entry with score 1–5 and non-empty reason. Stale entries for criteria removed from the rubric are ignored in averages and reports.
- Rubric edits: `name` and `definitions` can change freely. If any saved entry's `rubric_hash` differs from the current criterion's `rubric_hash`, `/api/state` adds a non-blocking warning: `N saved scores were made with different rubric wording.` Changing a criterion `id` starts that criterion's scores over; old entries remain on disk but are ignored. Renaming a clip file loses its scores (README says so).

### 2.3 HTTP API (`127.0.0.1` only)

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | `web/index.html` |
| GET | `/static/<file>` | `web/app.mjs`, `web/core.mjs`, `web/style.css` only (whitelist, no traversal) |
| GET | `/api/state` | `{rubric, clips, stats, clips_dir, progress_file, starter_wording, warning}`; 422 `{error}` if the rubric is invalid |
| GET | `/api/audio/<url‑encoded clip_id>` | audio bytes, explicit MIME by extension, HTTP Range (206) |
| PUT | `/api/score` | body `{clip_id, criterion_id, score, reason}` → upsert |
| DELETE | `/api/score?clip_id=…&criterion_id=…` | clear one score (used when the reason is emptied) |
| POST | `/api/export` | write CSV + HTML; 409 `{error}` if no clip has any score |
| GET | `/exports/<name>` | download a generated report (`report_*.csv` / `report_*.html` only) |

`/api/state` shape:
```json
{
  "rubric": { "version": 1, "criteria": [ ... ] },
  "clips": [
    {
      "id": "clip 01.wav",
      "name": "clip 01.wav",
      "scores": { "naturalness": { "score": 4, "reason": "…", "rubric_hash": "…", "updated_at": "…" } }
    }
  ],
  "stats": { "total": 12, "complete": 6, "started": 8 },
  "clips_dir": "C:\\Users\\nicol\\tagalog-clip-rater\\clips",
  "progress_file": "C:\\Users\\nicol\\tagalog-clip-rater\\data\\progress-ab12cd34.json",
  "starter_wording": true,
  "warning": null
}
```
`started` = clips with at least one saved entry; `complete` = clips with every criterion saved.

Validation and errors (JSON responses, `Content-Type: application/json; charset=utf-8`, `Cache-Control: no-store`):
- MIME types are an explicit map, never `mimetypes.guess_type`: `.html→text/html; charset=utf-8`, `.mjs→text/javascript; charset=utf-8`, `.css→text/css; charset=utf-8`, `.wav→audio/wav`, `.mp3→audio/mpeg`, `.m4a→audio/mp4`.
- State-changing requests: `PUT` and `POST` must have `Content-Type: application/json`; `DELETE` has no body and needs no Content-Type. For all three, if an `Origin` header is present it must be `http://127.0.0.1:<port>` or `http://localhost:<port>` for the server's current port; otherwise 403. A missing `Origin` is allowed (same-origin GET/navigation and test clients).
- Unknown `/api/*` path → 404 `{error:"Not found"}`.
- `PUT /api/score`: reject body > 8192 bytes (413); malformed JSON or non-object (400); unknown `clip_id` not in the current folder listing (400 `unknown clip_id`); unknown `criterion_id` not in the rubric (400 `unknown criterion_id`); non-int/bool score or out of 1–5 (400 `score must be an integer 1-5`); empty/whitespace reason (400 `reason is required`); reason > 200 chars after normalisation (400 `reason is too long`). On success 200 `{ok:true, clip_id, criterion_id, score, reason, rubric_hash, updated_at}`. A failed request must not change the progress file.
- `DELETE /api/score`: same id validation; 200 `{ok:true}` whether or not an entry existed.
- `POST /api/export`: no clip with any score → 409 `{error:"No scored clips to export."}`; otherwise 200 `{csv:"report_….csv", html:"report_….html", included:8, skipped:4, complete:6, generated_at:"…"}`.
- Static and API responses: catch `ConnectionAbortedError` / `BrokenPipeError` / `ConnectionResetError` when writing (the `<audio>` element cancels requests routinely) and return without a traceback.
- Server: `ThreadingHTTPServer`, bound to `127.0.0.1` only, `--port` default 8765, `--clips` default `<root>\clips`, `--no-browser`. Missing clips folder is not an error: clip list is empty and `clips_dir` is shown. Port in use → print `Port <n> is in use. Try --port <n+1>.` and exit non-zero. Override `log_message` to keep one short line per request or silence it.

### 2.4 Export format

Rows include every clip that has **at least one** saved criterion entry, in folder order. Clips with no saved entries are skipped (`skipped`). A row is complete when every current criterion is scored with a reason.

- CSV (`utf-8-sig` so Excel shows Tagalog characters correctly, `newline=""`): header `Clip`, then for each rubric criterion `{Name} score`, `{Name} reason`, then `Average`, then `Complete`. Unscored cells are empty. `Average` is the mean of that clip's criterion scores when complete, formatted to 2 decimals, and empty when incomplete. `Complete` is `Yes` or `No`. Standard `csv` quoting.
- HTML: one self-contained page with inline CSS, print-friendly (`@media print`), header `Tagalog Clip Rating Report`, generated timestamp, clip count (`8 clips: 6 complete, 2 partial`), a table (clip, per criterion score + reason, average, complete), and an appendix listing each criterion with its five definitions. Every dynamic string escaped with `html.escape`. No scripts, no external assets.
- File names use local time: `report_YYYYMMDD-HHMMSS.csv` and `.html`; if a name exists, append `-2`, `-3`, …

---

## 3. UI behaviour (`web/`)

- **Layout:** header with app title, clips-folder path, `Refresh` button, save status, and `Export report` button. Left column: clip list. Right: player + rubric.
- **Banners:** starter rubric banner when `starter_wording` is true; warning banner when `warning` is non-null; rubric error banner when `/api/state` returns 422.
- **Clip list:** each row shows filename and a badge `n/<criteria>` (criteria complete); complete rows get a check mark. Selecting a clip loads it into the single `<audio>` element (no autoplay on select). Clicking another clip while playing pauses the previous one.
- **Player:** `Play` / `Pause` toggle, `Replay` (`currentTime = 0; play()`), read-only progress bar and `0:12 / 0:34` time. Every `audio.play()` call ends in `.catch(() => {})` so a quick clip switch does not leave an unhandled `AbortError`. On `error`, show `This file could not be played in the browser. Try Edge or Chrome, or convert it to wav.`
- **Scoring card per criterion:** name, `<input type="range" min="1" max="5" step="1">` with `1 2 3 4 5` labels, and all five definitions listed beside the slider with the selected level highlighted. When no score is saved, show `Not scored` and highlight nothing. Below: `<input type="text" maxlength="200">` placeholder `One-line reason for this score`.
- **All dynamic DOM text uses `textContent`/`createElement`; never `innerHTML` with data.**
- **Saving rules:** a criterion is saved only when a score is chosen **and** the reason is non-empty. All saves go through one queue (one in-flight request at a time; the newest value for a criterion wins; never two concurrent requests for the same criterion). Slider moved with an empty reason → row shows `Reason required`, nothing is sent. Typing a reason saves after a 500 ms debounce; blur and `visibilitychange` (tab hidden) flush immediately; on `pagehide` send pending changes with `fetch(..., {keepalive:true})`. Clearing the reason of a saved criterion → `DELETE /api/score`; the saved score is removed (badge drops) and the card shows `Reason required`; after reload it is `Not scored`. Header status: `Saving…` → `Saved HH:MM:SS`; on failure `Save failed — retrying` and retry every 1.5 s until it succeeds; pending edits stay on screen.
- **Reload:** page fetches `/api/state`; saved scores, reasons, definition highlight and completion badges restore; selection defaults to the first clip (or keeps the current one across `Refresh` if it still exists).
- **Export:** disabled when `stats.started === 0`; label `Export report (6 complete)`. After POST success, show links `report_….csv` and `report_….html` (download + open in new tab) and `8 clips exported (6 complete, 2 partial), 4 not started`.
- **Empty/error states:** no audio files → `No .wav, .mp3 or .m4a files in <clips_dir>. Add files and press Refresh.`; invalid rubric → banner with the server's `error` text and no scoring cards; corrupt progress → amber banner with the warning.
- **Styling:** clean paper-like light theme, system fonts, no CDN, no emoji; readable at 1366×768 with the rubric area scrolling if needed.

---

## 4. Build plan

Each task is one Hermes task. Run the Test command from `C:\Users\nicol\tagalog-clip-rater` after it and add one line to `docs/PROGRESS.md` (task, date, result). For tasks with a **Browser script**, Hermes runs it with its browser tool, checks the console is clean, saves a screenshot path in `docs/PROGRESS.md`, and the user can repeat the numbered steps by hand.

### Task 0 — Scaffold
**Files:** directories `rater/`, `web/`, `clips/`, `data/`, `exports/`, `tests/`, `docs/gates/`, `.hermes/plans/`; `rater/__init__.py`; `clips/README.txt` (`Put .wav, .mp3 or .m4a clips in this folder.`); `.gitignore` (`__pycache__/`, `*.pyc`, `data/progress*.json`, `exports/`, `clips/*.wav`, `clips/*.mp3`, `clips/*.m4a`, `.DS_Store`, `Thumbs.db`); `start.bat` (`@echo off`, `cd /d "%~dp0"`, `python app.py`, `pause`); `README.md` stub; `docs/PROGRESS.md` header.
**Test:** `python -m unittest discover -s tests -v` → `Ran 0 tests`, exit 0 (layout smoke test); `python -c "import rater"` exits 0.
**Pass:** folders and files exist; command exits 0.

### Task 1 — Rubric template and validator
**Files:** `rubric.example.json` (exact content in §2.1), `rubric.json` (copy of example), `rater/rubric.py`, `tests/test_rubric.py`.
**Build:** `load_rubric(path) -> dict` reads UTF-8 JSON, calls `validate_rubric(data)`, returns the data as-is on success or raises `RubricError` (subclass of `ValueError`, messages name the exact path). `load_rubric` wraps `JSONDecodeError` and `OSError` in `RubricError`. `rubric_hash(criterion) -> str` as in §2.1. `same_as_example(rubric, example) -> bool` compares ids, names and definitions after strip.
**Test:** `python -m unittest discover -s tests -p "test_rubric.py" -v`. Tests: shipped example loads and keeps the four criteria in order; each has `"1"`..`"5"`; missing definition raises with the path in the message; definitions key missing raises; empty name raises; duplicate id raises; bad JSON raises `RubricError`; ids that fail the regex raise; extra unknown keys are ignored; hash changes when one definition changes and is stable otherwise; `same_as_example` is true for the shipped copy and false after one wording change.
**Pass:** all rubric tests pass.

### Task 2 — Progress store
**Files:** `rater/store.py`, `tests/test_store.py`.
**Build:** `ProgressStore(path)` with `path`, `lock`, `warning`; `progress_path(data_dir, clips_dir) -> Path` implementing the `<hash8>` rule in §2.2; methods `load() -> dict`, `set_score(clip_id, criterion_id, score, reason, rubric_hash="") -> dict` (returns the stored entry), `clear_score(clip_id, criterion_id) -> None`. Normalise reason with `" ".join(reason.split())`. Atomic write with fsync + `os.replace` retry as in §2.2. Corrupt/invalid load backs up as in §2.2. The store validates score type/range and reason length/non-empty; it does not know the rubric or clip list (server does). New score entries go under `data["clips"][clip_id][criterion_id]`; `updated_at` on entry and root; `clips_dir` recorded when passed to `load`/first save.
**Test:** `python -m unittest discover -s tests -p "test_store.py" -v`. Tests: fresh load is empty; set + reload round-trip; overwrite updates score/reason/hash; rejects scores `0`, `6`, `True`, `"4"`, `4.0`; rejects empty/whitespace reason; rejects 201-char reason; collapses newlines/tabs in reason; clear removes entry and empty clip; clear on absent entry is a no-op; corrupt file (bad JSON, wrong version, clips not an object) is backed up with `progress.corrupt-` prefix and load returns empty with a warning; no `.tmp` file remains after save; `os.replace` raising `PermissionError` twice then succeeding is retried and the file is saved (mock patch); 8 threads × 25 distinct `set_score` calls leave 200 entries and valid JSON; different `clips_dir` values give different progress paths.
**Pass:** all store tests pass.

### Task 3 — CSV and HTML reports
**Files:** `rater/report.py`, `tests/parity_cases.json`, `tests/test_report.py`.
**Build:** `NoScoredClipsError(Exception)`; `build_rows(rubric, clips, progress) -> (rows, skipped)` where rows include every clip with ≥1 saved criterion entry, in clip order: `{clip_id, scores, reasons, complete, average}` (`average` float or `None` when incomplete); `skipped` = clips with no saved entries; `write_csv(path, rubric, rows)`; `write_html(path, rubric, rows, complete_count, generated_at)`; `export_reports(exports_dir, rubric, clips, progress, now=None) -> dict` returning `{"csv", "html", "included", "skipped", "complete", "generated_at"}`; raises `NoScoredClipsError`. Collision suffix logic as in §2.4. HTML as in §2.4; no JS.
**Test:** `python -m unittest discover -s tests -p "test_report.py" -v`. Tests: average `4,4,5,4 → 4.25`; a clip with 2 of 4 criteria is included with blank average and `No` in `Complete`; a fully scored clip is `Yes`; a clip with no scores is excluded and counted in `skipped`; CSV starts with BOM, header has one score+reason pair per criterion plus `Average` and `Complete`; values quoted correctly for reasons containing comma and quote; Tagalog text survives intact; HTML escapes a clip name `a<script>.wav` and a reason containing `<b>`; HTML has no `<script>`; `NoScoredClipsError` when nothing scored; collision produces `-2`; `tests/parity_cases.json` cases (complete/partial/empty, averages) all pass here.
**Pass:** all report tests pass; view a generated HTML file in a browser and print-preview it.

### Task 4 — Server core: static, state, clip listing
**Files:** `rater/server.py`, `app.py`, `web/index.html` (minimal shell linking `/static/style.css` and `/static/app.mjs`), `web/style.css` (empty shell), `web/app.mjs` (placeholder), `tests/helpers.py`, `tests/test_server.py`.
**Build:** `RaterContext` dataclass holding `root`, `clips_dir`, `data_dir`, `exports_dir`, `rubric_path`, `example_rubric_path`, `web_dir`, `store`; `ensure_rubric(ctx)` copies `rubric.example.json` to `rubric.json` when missing (and errors clearly if both are missing); `list_clips(clips_dir) -> list[dict]` per §2.2 (skip files that vanish); `make_handler(ctx)` returning a `BaseHTTPRequestHandler` subclass with routing for the routes added so far and the explicit MIME map; `serve(ctx, port, open_browser) -> None` using `ThreadingHTTPServer` on `127.0.0.1`; port in use raises SystemExit with the message in §2.3. `app.py` parses `--clips`, `--port` (8765), `--no-browser`, resolves paths relative to `app.py`'s folder, calls `serve`. `tests/helpers.py` `make_env()` creates a temp root with `clips/`, `data/`, `exports/`, copies `rubric.example.json` and `rubric.json`, generates a 1-second 16-bit mono 8 kHz wav with the stdlib `wave` module, starts a server on port 0 in a daemon thread, returns `{base_url, root, clips_dir, data_dir, stop()}`.
**Test:** `python -m unittest discover -s tests -p "test_server.py" -v`. Tests: `GET /api/state` 200 and lists 2 clips sorted from a temp folder containing `.wav`, `.mp3`, `.m4a`, `.txt`, `.json`; rubric names present; `stats.total` correct; `starter_wording` true with the shipped copy and false after editing one definition; removing `rubric.json` makes `/api/state` recreate it from the example; invalid rubric file → 422 with path in `error`; missing clips dir → 200 with empty list; `GET /` 200 `text/html; charset=utf-8`; `GET /static/app.mjs` 200 `text/javascript; charset=utf-8`; `GET /static/../app.py` 404; unknown API route 404 JSON; `GET /api/state` after writing the per-folder progress file shows saved scores; `serve` on an occupied port exits non-zero with `is in use`.
**Pass:** all server tests pass; `python app.py --help` prints usage.

### Task 5 — Audio streaming with Range
**Files:** `rater/server.py`, `tests/test_server.py`.
**Build:** `GET /api/audio/<id>`: URL-decode, look up the id in the current clip listing (never join a client path); explicit MIME map; `Accept-Ranges: bytes`; no Range → 200 full file; `Range: bytes=start-end` or `bytes=start-` → 206 with `Content-Range` and `Content-Length`; unsatisfiable start → 416 with `Content-Range: bytes */size`; stream in 64 KB chunks; catch aborted connections and return quietly; support `HEAD`; unknown id → 404. Suffix ranges (`bytes=-N`) and multi-ranges are not supported (treated as 416); seeking UI is v2.
**Test:** `python -m unittest discover -s tests -p "test_server.py" -v`. Tests: full GET bytes equal the temp wav, correct `Content-Type`; `bytes=0-99` → 206, 100 bytes, correct `Content-Range`; `bytes=100-` returns the tail; start beyond EOF → 416; `HEAD` has no body and correct `Content-Length`; id with spaces and parentheses is found via URL encoding; unicode filename works; `../` and unknown ids → 404.
**Pass:** all server tests pass.

### Task 6 — Score API
**Files:** `rater/server.py`, `tests/test_server.py`.
**Build:** implement `PUT /api/score` and `DELETE /api/score` exactly as in §2.3, including the Content-Type/Origin rules (PUT/POST require JSON Content-Type; DELETE does not; allowed Origin is the same host and port). Validate against the **current** rubric and clip listing on every request; pass `rubric_hash(criterion)` to the store. Enforce the 8 KB body cap while reading. No partial writes on validation failure. `/api/state` adds `starter_wording`, the rubric-wording warning count when any stored `rubric_hash` differs, and `warning` combines it with the store's load warning.
**Test:** `python -m unittest discover -s tests -p "test_server.py" -v`. Tests: valid PUT returns 200 and is visible in `/api/state` and in the per-folder progress file on disk; second PUT overwrites; a fresh `RaterContext` on the same data dir sees the saved value; DELETE removes it and is idempotent; each invalid case from §2.3 returns 400 and leaves the progress file byte-identical; body > 8192 → 413; malformed JSON → 400; unknown clip id / criterion id → 400 with `unknown clip_id` / `unknown criterion_id` in `error`; missing reason → 400 with `reason is required`; `Origin: http://127.0.0.1:<port>` → 200 for PUT and DELETE; no Origin → 200; `Origin: http://evil.example` → 403; PUT without `application/json` → 400; DELETE without Content-Type → 200; changing a definition then reading state shows the rubric-wording warning.
**Pass:** all server tests pass.

### Task 7 — GATE 1: contract review (Claude MCP)
**Files:** `docs/gates/GATE_1_BRIEF.md`, `docs/PROGRESS.md`.
**Build:** write the brief pointing at absolute paths: `docs\PLAN.md` §2, `rubric.example.json`, `rubric.json`, `rater\rubric.py`, `rater\store.py`, `rater\report.py`, `rater\server.py`, `tests\test_*.py`. Checklist, each requiring a `file:line` or test name in the answer: (1) rubric validation rejects every malformed shape in §2.1 and `starter_wording` flips when wording changes; (2) a score cannot exist without a reason in the data model, API and tests; (3) atomic write, fsync/retry and corrupt-file backup behave as specified — name the test; (4) export includes partial clips with blank average, `Complete` column, and 409 only when nothing is scored; (5) Range handling is correct for 200/206/416 and ids are resolved only from the listing; (6) no outbound network calls, no AI scoring, no company rubric text, no dependency outside the stdlib — run the greps and report hits; (7) tests assert specific error text, not just status codes; (8) positive and negative `Origin` cases are both tested. Call the reviewer (see §6) with a prompt under ~350 chars naming the brief file. If the agent returns an authentication error, stop, tell the user to run `claude auth login`, and do not substitute a self-review. If the reviewer cannot read the path (sandboxed working directory), run the same review with `claude -p "<same short prompt>" --add-dir <project> --permission-mode plan` from the project folder and log which path was used.
**Test:** every checklist item in `docs/PROGRESS.md` has an answer with `file:line` or test name; each finding is triaged accepted (with the re-check) or rejected (with the reason); accepted defects fixed with tests, or scheduled by editing `docs/PLAN.md` before Task 8.
**Pass:** verdict recorded; every checklist item answered with evidence; no unresolved accepted defect.

### Task 8 — Frontend shell: clip list, player, core helpers
**Files:** `web/index.html`, `web/style.css`, `web/core.mjs`, `web/app.mjs`, `tests/test_core.mjs`.
**Build:** `core.mjs` exports `normalizeReason(s)`, `isCriterionComplete(entry)`, `isClipComplete(rubric, clipScores)`, `clipAverage(rubric, clipScores)`, `completeClipCount(rubric, clips)`, `startedClipCount(clips)`. `app.mjs` fetches `/api/state`, renders the header, banners, clip list (badges), empty/error states, and the player with `Play`/`Pause`/`Replay` and time display; selects the first clip; `audio.src = '/api/audio/' + encodeURIComponent(id)`; on clip switch pause first. Wrap every `play()` in `.catch(() => {})`. Render the scoring cards container empty for now. Use `textContent`/`createElement` only.
**Test:** `node --test tests/test_core.mjs` (helpers: complete/incomplete, missing reason, bad score types, averages, counts against `tests/parity_cases.json`) and `python -m unittest discover -s tests -p "test_server.py" -v`.
**Browser script:** (1) start `python app.py` with a folder containing at least two audio files of different lengths; (2) open the page — both clips listed, sorted; (3) select clip 1, press Play, wait 2 s — time advances; (4) press Pause — time stops; wait, press Play, then Replay — time returns to the start and plays; (5) select clip 2 while playing — clip 1 stops and clip 2 is loaded, not playing; (6) rename/remove nothing; console has zero errors.
**Pass:** Node and server tests pass; numbered browser script passes and screenshot path is in `docs/PROGRESS.md`.

### Task 9 — Scoring cards: sliders, definitions, reason input (display only)
**Files:** `web/index.html`, `web/style.css`, `web/app.mjs`, `tests/test_core.mjs`.
**Build:** render one card per rubric criterion for the selected clip: slider, `1..5` labels, all five definitions beside the slider with the active level highlighted, `Not scored` state, reason input, `Reason required` hint. Slider and reason update in-memory state only in this task (no saving yet); the definition highlight follows the slider. Show the rubric error banner (422) with no cards when the rubric is invalid.
**Test:** `node --test tests/test_core.mjs` and `python -m unittest discover -s tests -p "test_server.py" -v`.
**Browser script:** (1) open a clip; (2) four criteria visible, each with slider 1–5 and five definitions; (3) move Naturalness to 4 — only the level-4 definition is highlighted; (4) type a reason in the reason field; (5) clear the reason and move Clarity to 2 — `Reason required` appears on Clarity; (6) reload — nothing is saved yet, all rows are `Not scored`; console has zero errors.
**Pass:** tests pass; browser script passes; screenshot logged.

### Task 10 — Autosave, restore, clear-on-empty-reason
**Files:** `web/app.mjs`, `web/core.mjs`, `tests/test_core.mjs`, maybe `web/style.css`.
**Build:** implement the save rules in §3: one save queue, latest value wins; PUT when score is 1–5 and reason is non-empty; DELETE when a saved score's reason is emptied; 500 ms debounce, immediate on blur and tab hidden, `keepalive` on `pagehide`; header status; retry every 1.5 s on failure; update badges after each success. On load, saved values restore and highlight. Put any non-DOM queue helpers in `core.mjs` and test them.
**Test:** `node --test tests/test_core.mjs` and `python -m unittest discover -s tests -v`.
**Browser script:** (1) choose Naturalness 4, type a reason → header shows `Saved`; (2) reload → score 4, reason, and level-4 highlight are restored; (3) clear the reason → badge drops to `3/4`, reload → Naturalness is `Not scored`; (4) move Fluency to 3 with an empty reason → `Reason required`, reload → still unscored; (5) enter all four scores and reasons → badge `4/4`; (6) stop the server with Ctrl+C, restart `python app.py`, reload → all four scores and reasons are still there; console has zero errors.
**Pass:** Node and Python tests pass; browser script passes; screenshot logged.

### Task 11 — Export button and downloads
**Files:** `rater/server.py` (`POST /api/export`, `GET /exports/<name>`), `web/app.mjs`, `web/index.html`, `tests/test_server.py`.
**Build:** `POST /api/export` uses `export_reports` with the current rubric/clips/progress; 409 when `NoScoredClipsError`. `GET /exports/<name>` accepts only `^report_[0-9]{8}-[0-9]{6}(-[0-9]+)?\.(csv|html)$` and serves from `exports/` with `Content-Disposition: attachment`; anything else 404. Frontend: export button disabled when `stats.started === 0`, label with complete count; after export show two download links and the included/skipped/complete message; keep existing links visible until next export.
**Test:** `python -m unittest discover -s tests -p "test_server.py" -v`. Tests: export with 2 complete + 1 partial + 1 unscored → 200, `included` 3, `skipped` 1, `complete` 2, both files exist, CSV data rows = 3, partial row has empty Average and `No`, HTML contains 3 clip names; export with nothing scored → 409 and no new file; `GET /exports/<returned csv>` 200 with attachment header; `GET /exports/../data/progress.json` and `GET /exports/not-a-report.txt` → 404.
**Browser script:** (1) with 0 scored clips the Export button is disabled; (2) score one clip fully and one partially, press Export → both files download, message shows `2 clips exported (1 complete, 1 partial)`; (3) open the CSV in Excel — Tagalog text is correct, partial row has blank average and `No`; (4) open the HTML — table, definitions appendix, print preview clean; console has zero errors.
**Pass:** server tests pass; browser script passes; screenshot logged.

### Task 12 — README, start.bat, edge states
**Files:** `README.md`, `start.bat`, small fixes in `web/`/`rater/`.
**Build:** README: what it does, why no AI scoring, requirements (Windows, Python 3.11, Edge/Chrome; Node 22 only for the optional JS unit tests), `python app.py` (or `start.bat`), where clips go (`clips\` or `--clips`), how to edit `rubric.json` (replace starter wording; ids are keys; keep `"1".."5"`; changing an id resets that criterion; renaming a clip loses its scores), where progress lives (`data\progress-<hash>.json`), how export works (partial clips included, blank average), how to run tests, privacy note (offline, localhost only). Verify each edge state in §3 fires correctly: missing clips dir, no audio files, invalid rubric, corrupt progress, unplayable audio, filename with spaces/unicode, 200-char reason.
**Test:** `python -m unittest discover -s tests -v` and `node --test tests/test_core.mjs`; manually check each edge state in a browser and log the result.
**Pass:** tests pass; every edge state behaves as specified.

### Task 13 — Final polish and acceptance
**Files:** `web/`, `rater/`, `docs/PROGRESS.md`.
**Build:** remove `console.log` noise; confirm no external URLs, no emoji in UI, no third-party imports outside the stdlib; check 1366×768 has no horizontal overflow; walk §5 with fresh eyes.
**Test:** `python -m unittest discover -s tests -v`; `node --test tests/test_core.mjs`; `python app.py --clips <temp folder> --port 8765` with a full browser walkthrough of §5 and zero console errors; `python app.py` with default `clips\` shows the empty state and still runs.
**Pass:** all automated tests pass; all §5 items demonstrated; screenshots logged.

### Task 14 — GATE 2: final review and acceptance
**Files:** `docs/gates/GATE_2_BRIEF.md`, `docs/PROGRESS.md`.
**Build:** write the brief listing the six v1 requirements and the rules, with absolute paths to the code, tests, `README.md`, a generated CSV and HTML in `exports/`, and the test commands. Ask the reviewer to: run both test commands; check each requirement against code and actual output; look for bypasses (score saved without reason, export omitting scored clips or including wrong averages, traversal via `/api/audio` or `/exports`, progress lost on restart, rubric edits breaking state, starter banner not clearing); confirm no company rubric/guideline/project name appears anywhere (grep); confirm no outbound network calls; flag anything extra that v1 does not need. Call the reviewer as in §6; if auth fails, stop and tell the user to run `claude auth login`. Then triage every claim, fix accepted defects, re-run both test suites, and log the verdict. Update `docs/PLAN.md` if anything changed.
**Test:** `python -m unittest discover -s tests -v`; `node --test tests/test_core.mjs`; manual acceptance from §5.
**Pass:** gate verdict recorded in `docs/PROGRESS.md`; every requirement 1–6 demonstrated; no open accepted defect.

---

## 5. Acceptance checklist

Run from `C:\Users\nicol\tagalog-clip-rater`:

```bash
python -m unittest discover -s tests -v
node --test tests/test_core.mjs
python app.py
```

1. `clips\` has `.wav`, `.mp3`, `.m4a` files → all appear sorted in the list.
2. Select a clip → Play, Pause, Replay work; switching clips stops the previous one.
3. Four criteria each show a 1–5 slider and all five definitions; the selected level is highlighted.
4. A score cannot be saved without a non-empty one-line reason; clearing the reason removes the score.
5. Close the browser and stop the server (`Ctrl+C`), restart `python app.py` → scores and reasons are still there.
6. `Export report` is disabled when nothing is scored; with scored clips it writes `exports\report_*.csv` and `.html`; partial clips appear with blank average and `No`; CSV opens in Excel with Tagalog text intact; HTML shows clip name, scores, reasons, average, and printed/PDF output is clean.
7. No network calls other than `127.0.0.1`; no AI scoring; no third-party Python packages; no company rubric or project names in the folder.
8. 1366×768: no horizontal overflow, no console errors.
9. `rubric.json` wording replaced with the user's own words; the starter banner is gone.

---

## 6. Claude MCP integration (how to call the gates)

1. Write the brief file first; put absolute paths, the exact question, and a numbered checklist in it.
2. Call `mcp__claude_code__Agent` with `subagent_type: "general-purpose"` and a prompt under ~350 chars that names the brief file (long prompts are silently truncated).
3. The reviewer reads the real files and returns findings; treat every finding as a hypothesis — re-open the file or re-run the test to verify, then record accepted or rejected with evidence in `docs/PROGRESS.md`.
4. A gate gates its phase, not unrelated work; do not rewrite the user's requirements to satisfy a reviewer. If a finding conflicts with the brief, surface the conflict.
5. If the MCP reviewer is sandboxed away from the project folder (its working directory is fixed when Hermes starts), run the same review from the project folder with `claude -p "<short prompt>" --add-dir "<project path>" --permission-mode plan --output-format text` and log that the CLI path was used.
6. If the agent returns an authentication error, stop and tell the user to run `claude auth login`; do not silently substitute a self-review.
7. GATE 0 (plan review) is complete: PASS WITH CORRECTIONS, 2026-12-30. GATE 1 runs after Task 6, before the frontend. GATE 2 runs after Task 13.

---

## 7. v2 backlog (explicitly NOT in v1)

- Click-to-seek and waveform view, loop-a-region; full byte-range/seek handling.
- Keyboard shortcuts: space play/pause, R replay, 1–5 score, Enter next clip.
- Per-clip notes; filter to incomplete clips; search; subfolder support.
- Native PDF export without the browser print dialog.
- Multiple rater profiles and blind inter-rater comparison (agreement rate, within-1 rate, simple correlation).
- AI-assisted first pass: transcript and suggested scores as a clearly marked draft that never overwrites human scores.
- Rubric versioning with per-version score history; import/export progress for backup.
- Resume audio position; playback speed control (0.75×/1×).
