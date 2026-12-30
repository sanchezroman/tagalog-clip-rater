# Tagalog Clip Rater

A small local app for rating Tagalog speech clips. You listen, score each clip 1-5 on four criteria with your own rubric, write a one-line reason for every score, and export a CSV and a printable HTML report.

Version 1 has **no AI scoring**: the ratings are yours. The app makes no network calls, runs offline on Windows, and needs only Python's standard library.

## Requirements

- Windows 10 or 11
- Python 3.11 (only the standard library, no `pip install`)
- A browser: Edge or Chrome is recommended for `.m4a` playback
- Node.js 22 is optional: it is used only by `tests/test_core.mjs`, not by the app

## Run it

From this folder:

```
python app.py
```

or double-click `start.bat`. The app starts on `http://127.0.0.1:8765/` and opens your browser. Press `Ctrl+C` in the terminal to stop it.

Options:

```
python app.py --clips "D:\speech\clips" --port 8766
python app.py --no-browser
```

- `--clips DIR` reads clips from another folder (default: `clips\`).
- `--port N` changes the port; if the port is in use the app says so and exits.
- `--no-browser` stops the app from opening a browser window on start.

## Clips

Put `.wav`, `.mp3` or `.m4a` files in `clips\` (or the folder passed with `--clips`). Version 1 reads the top level of that one folder, not subfolders. Press **Refresh** after adding or removing files.

The player has **Play/Pause** and **Replay**. `.m4a` files must be AAC; an ALAC `.m4a` will show the browser's "could not be played" message - convert it to wav or AAC. `.wav` and `.mp3` play in any modern browser.

## The rubric is yours

`rubric.json` holds the four criteria (Naturalness, Clarity, Pronunciation, Fluency) and the five definitions for each score. The shipped file contains plain starter wording; replace it with your own words before you start rating.

- Edit the `"definitions"` text for levels `"1"` to `"5"` (each 1-200 characters). Keep the level keys `"1".."5"`.
- `id` is the key saved scores use. Changing a `name` or a definition is safe; changing an `id` starts that criterion's scores over.
- The app reads the rubric each time the page loads or you press **Refresh**. While the wording still matches `rubric.example.json`, a banner reminds you that the starter text is still in place.
- `criteria` may hold 1 to 8 items. Each `id` must match `^[a-z0-9_]{1,32}$`, and `name` is at most 40 characters.
- If a saved score was made with different wording, the page shows a warning; the scores stay, but the words have changed under them.

The rubric lives only in `rubric.json`; no rubric, guideline or wording from any company is built into the app.

## Where progress is saved

Scores and reasons save automatically as you rate. The file is:

```
data\progress-<hash8>.json
```

Each clips folder gets its own progress file (the `<hash8>` comes from the folder path), so two different clip folders never share scores. Closing the browser and stopping the app is safe; reopen and everything is still there.

- A score is saved only when it has a score 1-5 **and** a non-empty one-line reason. Clearing the reason removes the score.
- Deleting a `progress-<hash8>.json` file resets that clips folder's ratings; a backup copy is kept if the app ever finds a corrupt file (`data\progress.corrupt-*.json`).
- Renaming a clip file loses that clip's scores, because the filename is the key.

## Export

Press **Export report** in the header. It writes two files to `exports\`:

- `report_YYYYMMDD-HHMMSS.csv` - opens in Excel with Tagalog text intact. Columns: `Clip`, then `score` + `reason` for each criterion, then `Average` and `Complete`.
- `report_YYYYMMDD-HHMMSS.html` - a self-contained page you can print to PDF from the browser, including the rubric appendix.

Clips with at least one saved score are included. A clip that is not fully scored appears with its scored cells, a blank `Average` and `Complete = No`; clips with no scores are skipped. The button is disabled until at least one clip has a score.

## Tests

```
python -m unittest discover -s tests -v
node --test tests/test_core.mjs
```

`node --test` is optional and only checks the shared scoring helpers; Node is not needed to run the app.

## Privacy and scope

- The server listens only on `127.0.0.1` and the page loads nothing from the internet.
- There is no account, no telemetry, and no AI scoring in v1. The text of the app and the rubric is local.
- Version 2 ideas (waveform view, keyboard shortcuts, multi-rater comparison, AI-assisted draft pass) are listed in `docs\PLAN.md` section 7 and are not part of this version.

## Files

```
app.py                  start here: python app.py
start.bat               double-click launcher
rubric.json             your rubric (edit this)
rubric.example.json     shipped template (used on first run and for the starter banner)
clips\                  put audio clips here
data\                   saved progress files
exports\                generated CSV and HTML reports
rater\                  rubric, store, report, server modules
web\                    page, styles, JS
tests\                  unittest and Node tests
docs\                   plan, progress log, review gates
```
