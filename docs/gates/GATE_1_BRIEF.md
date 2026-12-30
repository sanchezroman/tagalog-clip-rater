# GATE 1 — contract review (after Task 6)

You are an independent reviewer. Do not write code and do not rewrite files. Read the artifacts below and answer the numbered checklist. For every item, cite a `file:line` or a test name as evidence. If an item fails, say exactly what is wrong and what test/line proves it.

Project root: `C:\Users\nicol\tagalog-clip-rater`

Read in full:
- `C:\Users\nicol\tagalog-clip-rater\docs\PLAN.md` (especially §2 data model, §3 UI rules, §4 Tasks 1–6)
- `C:\Users\nicol\tagalog-clip-rater\rubric.example.json`
- `C:\Users\nicol\tagalog-clip-rater\rubric.json`
- `C:\Users\nicol\tagalog-clip-rater\rater\rubric.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\store.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\report.py`
- `C:\Users\nicol\tagalog-clip-rater\rater\server.py`
- `C:\Users\nicol\tagalog-clip-rater\app.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_rubric.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_store.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_report.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\test_server.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\helpers.py`
- `C:\Users\nicol\tagalog-clip-rater\tests\parity_cases.json`

You may run the test suite from the project root: `python -m unittest discover -s tests -v` (Python 3.11, stdlib only). Do not modify anything.

Checklist — answer each with evidence, not opinion:
1. Rubric validation rejects every malformed shape in PLAN §2.1 (missing/empty/too-long definition, unexpected level key, duplicate id, bad id, empty name, wrong version, bad JSON) and `starter_wording` flips to false when one word changes.
2. A score cannot exist without a non-empty reason at three layers: data model, store, API. Find any code path that can persist a score with an empty reason, or clear a score without the API call.
3. Atomic writes: whole load→mutate→write is inside one lock; fsync and PermissionError retry are present; a corrupt file (bad JSON, wrong version, clips not an object) is backed up with `progress.corrupt-*` and surfaced through `warning` in `/api/state`. Name the tests.
4. Export: rows include every clip with at least one valid saved score; partial clips have blank average and `Complete = No`; `skipped` counts clips with no valid scores; 409 only when nothing is scored; CSV is `utf-8-sig` with the expected header; HTML escapes names and reasons. Name the tests.
5. Audio Range: 200 full, 206 for `bytes=start-end` and `bytes=start-`, 416 for unsatisfiable/suffix/multi-range, id lookup only from the listing (no path join), HEAD works, aborted connections are swallowed. Name the tests.
6. Security and scope: no outbound network calls; no AI scoring; no third-party imports (check imports in `rater/` and `tests/`); state-changing requests enforce the Content-Type/Origin rules in PLAN §2.3; no company rubric, guideline or project name appears in any source, test, rubric or doc file under the project. Run greps for `http`, `www.`, `requests`, `urllib.request` usage outside tests, and inspect hits. Report actual hits.
7. Tests assert specific failure reasons (error strings such as `unknown clip_id`, `unknown criterion_id`, `reason is required`, `score must be an integer 1-5`) and not just status codes. Flag any test that would pass without exercising the named behaviour.
8. Positive and negative Origin cases are both tested (same-origin 200, evil origin 403, missing Origin allowed), and DELETE is allowed with no Content-Type while PUT without JSON Content-Type is 400.

Also check for contract mismatches between server and the upcoming frontend in PLAN §3: state field names, score response shape, error shape, export response shape.

End with: overall verdict (PASS / PASS WITH CORRECTIONS / REVISE), then a numbered list of findings ranked by severity, each with `file:line` or test name and a concrete fix. Reply with specific findings and concise next steps. Do not rewrite whole files.
