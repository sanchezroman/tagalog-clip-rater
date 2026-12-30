"""CSV and printable HTML reports for scored clips."""

from __future__ import annotations

import csv
import html
from datetime import datetime
from pathlib import Path


class NoScoredClipsError(Exception):
    """Raised when no clip has any saved score to export."""


def _valid_entry(entry) -> bool:
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("score"), int)
        and not isinstance(entry.get("score"), bool)
        and 1 <= entry["score"] <= 5
        and isinstance(entry.get("reason"), str)
        and bool(entry["reason"].strip())
    )


def build_rows(rubric, clips, progress):
    """Return (rows, skipped). Rows cover clips with at least one valid score."""
    criteria = rubric.get("criteria", [])
    saved_clips = (progress or {}).get("clips", {}) if isinstance(progress, dict) else {}
    rows = []
    skipped = 0
    for clip in clips:
        clip_id = clip["id"]
        saved = saved_clips.get(clip_id)
        if not isinstance(saved, dict) or not saved:
            skipped += 1
            continue
        scores = {}
        reasons = {}
        for criterion in criteria:
            entry = saved.get(criterion["id"])
            if _valid_entry(entry):
                scores[criterion["id"]] = entry["score"]
                reasons[criterion["id"]] = entry["reason"].strip()
        if not scores:
            skipped += 1
            continue
        complete = len(scores) == len(criteria) and all(criterion["id"] in scores for criterion in criteria)
        average = None
        if complete and criteria:
            average = round(sum(scores[c["id"]] for c in criteria) / len(criteria), 2)
        rows.append(
            {
                "clip_id": clip_id,
                "scores": scores,
                "reasons": reasons,
                "complete": complete,
                "average": average,
            }
        )
    return rows, skipped


def write_csv(path, rubric, rows) -> None:
    criteria = rubric["criteria"]
    header = ["Clip"]
    for criterion in criteria:
        header.extend([f"{criterion['name']} score", f"{criterion['name']} reason"])
    header.extend(["Average", "Complete"])

    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            values = [row["clip_id"]]
            for criterion in criteria:
                cid = criterion["id"]
                values.append(row["scores"].get(cid, ""))
                values.append(row["reasons"].get(cid, ""))
            values.append(f"{row['average']:.2f}" if row["average"] is not None else "")
            values.append("Yes" if row["complete"] else "No")
            writer.writerow(values)


_HTML_STYLE = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 32px; color: #1f2328; background: #fbfaf7;
       font-family: "Segoe UI", Arial, sans-serif; font-size: 14px; line-height: 1.45; }
h1 { font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: 26px; margin: 0 0 4px; }
.meta { color: #5a6058; margin: 0 0 22px; }
table { width: 100%; border-collapse: collapse; background: #fff; margin: 0 0 28px; }
th, td { border: 1px solid #cfcbc0; padding: 8px 10px; vertical-align: top; text-align: left; }
th { background: #eef0ea; font-size: 12px; text-transform: uppercase; letter-spacing: 0.03em; }
td.clip { font-weight: 600; white-space: nowrap; }
td.score { white-space: nowrap; }
td.score strong { font-size: 16px; }
td.score .reason { color: #3a3f36; min-width: 140px; }
td.avg { white-space: nowrap; font-weight: 600; }
td.complete { white-space: nowrap; }
h2 { font-family: Georgia, "Times New Roman", serif; font-weight: 600; font-size: 18px; margin: 0 0 10px; }
.rubric { border-top: 1px solid #cfcbc0; padding-top: 18px; }
.rubric-item { margin: 0 0 12px; }
.rubric-item h3 { font-size: 14px; margin: 0 0 4px; }
.rubric-item dl { margin: 0; display: grid; grid-template-columns: 28px 1fr; gap: 2px 8px; }
.rubric-item dt { font-weight: 700; }
.rubric-item dd { margin: 0; }
@media print {
  body { margin: 12mm; background: #fff; }
  table { page-break-inside: auto; }
  tr { page-break-inside: avoid; }
  th { background: #eef0ea !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
"""


def write_html(path, rubric, rows, complete_count, generated_at) -> None:
    criteria = rubric["criteria"]
    partial_count = len(rows) - complete_count
    esc = html.escape

    header_cells = "<th>Clip</th>" + "".join(
        f"<th>{esc(criterion['name'])}</th>" for criterion in criteria
    ) + "<th>Average</th><th>Complete</th>"

    body_rows = []
    for row in rows:
        cells = [f'<td class="clip">{esc(row["clip_id"])}</td>']
        for criterion in criteria:
            cid = criterion["id"]
            score = row["scores"].get(cid)
            reason = row["reasons"].get(cid, "")
            if score is None:
                cells.append('<td class="score"></td>')
            else:
                cells.append(
                    f'<td class="score"><strong>{score}</strong>'
                    f'<div class="reason">{esc(reason)}</div></td>'
                )
        avg_text = f"{row['average']:.2f}" if row["average"] is not None else ""
        cells.append(f'<td class="avg">{avg_text}</td>')
        cells.append(f'<td class="complete">{"Yes" if row["complete"] else "No"}</td>')
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    rubric_items = []
    for criterion in criteria:
        defs = "".join(
            f"<dt>{esc(level)}</dt><dd>{esc(criterion['definitions'][level])}</dd>"
            for level in ("1", "2", "3", "4", "5")
        )
        rubric_items.append(
            f'<div class="rubric-item"><h3>{esc(criterion["name"])}</h3><dl>{defs}</dl></div>'
        )

    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tagalog Clip Rating Report</title>
<style>{_HTML_STYLE}</style>
</head>
<body>
<h1>Tagalog Clip Rating Report</h1>
<p class="meta">Generated {esc(generated_at)} &middot; {len(rows)} clip(s): {complete_count} complete, {partial_count} partial</p>
<table>
<thead><tr>{header_cells}</tr></thead>
<tbody>
{"".join(body_rows)}
</tbody>
</table>
<div class="rubric">
<h2>Rubric</h2>
{"".join(rubric_items)}
</div>
</body>
</html>
"""
    Path(path).write_text(document, encoding="utf-8")


def export_reports(exports_dir, rubric, clips, progress, now=None) -> dict:
    rows, skipped = build_rows(rubric, clips, progress)
    if not rows:
        raise NoScoredClipsError("No scored clips to export.")
    now = now or datetime.now().astimezone()
    out_dir = Path(exports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    base = f"report_{stamp}"
    n = 2
    while (out_dir / f"{base}.csv").exists() or (out_dir / f"{base}.html").exists():
        base = f"report_{stamp}-{n}"
        n += 1
    generated_at = now.isoformat(timespec="seconds")
    complete_count = sum(1 for row in rows if row["complete"])
    write_csv(out_dir / f"{base}.csv", rubric, rows)
    write_html(out_dir / f"{base}.html", rubric, rows, complete_count, generated_at)
    return {
        "csv": f"{base}.csv",
        "html": f"{base}.html",
        "included": len(rows),
        "skipped": skipped,
        "complete": complete_count,
        "generated_at": generated_at,
    }
