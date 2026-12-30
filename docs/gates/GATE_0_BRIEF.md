# GATE PLAN — review of the v1 plan

You are an independent reviewer for a small local app plan. Do not write code or rewrite files. Read the draft plan and check it against the user's requirements.

Read in full:
- `C:\Users\nicol\tagalog-clip-rater\docs\PLAN.md`

The user's requirements, verbatim in substance:
1. Load one or more audio clips (wav, mp3, m4a) from a folder.
2. Play each clip with play, pause and replay.
3. Score each clip 1–5 on the user's own rubric: Naturalness, Clarity, Pronunciation, Fluency. Show the user's short definition for each score level next to the slider.
4. Require a one-line written reason for each score.
5. Save progress automatically so the user can close and come back.
6. Export a clean report (CSV and a simple PDF or HTML page) with clip name, scores, reasons, and an average per clip.
Rules: no AI scoring in v1; the rubric lives in an editable JSON file in the user's own words; do not use any company's rubric, guidelines or project names; keep it simple, offline on Windows, one command to start; pick the simplest stack and justify it in two lines.
Deliverables: stack + folder structure; data model; numbered build plan where each step is one Hermes task with a test the user can run; a separate v2 list.

Please answer these, numbered, with specific file/section references. Be concise; do not rewrite the plan.

1. Does the plan satisfy each of the six requirements and the four rules? Name anything missing, contradicted, or over-built. In particular: is scoring gated on a reason in the data model as well as the UI? Does "editable JSON rubric" mean the user's own words are actually used, or does the seed wording risk substituting the plan author's words? Does the export rule (only complete clips) match "export a clean report"?
2. Is Python stdlib + browser the right simplest stack here? Consider Windows, wav/mp3/m4a playback in Edge/Chrome, the `python app.py` one-command rule, and whether a no-dependency Range implementation is worth it. Any playback or Windows-specific pitfall the plan misses (audio codecs, port, file locking, Excel CSV encoding, browser autoplay policy)?
3. Is the data model sound? Check rubric/progress keying, rubric edits (renamed/removed criteria), stale scores, atomic write and corrupt-file handling, and whether clip identity by filename breaks with subfolders or duplicate names.
4. Are the tests real? Flag any test that would pass without exercising the named behavior, and any requirement not covered by an automated test. Is the plan's per-task test command enough for the frontend tasks, or is a runnable browser check missing?
5. Is the build plan ordered correctly and small enough per task? Any undefined dependency between tasks, or an API contract mismatch between the server tasks and the frontend tasks?
6. Is the Claude MCP gate use appropriate, and are the gate checklists specific enough to catch defects? Anything that looks like theatre?
7. Anything that adds unnecessary input, fields, or gates for a single-rater local tool and should be cut from v1.

End with: your overall verdict (PASS / PASS WITH CORRECTIONS / REVISE), and the top 3 changes you would make before implementation. Reply with specific findings and concise next steps. Do not rewrite whole files.
