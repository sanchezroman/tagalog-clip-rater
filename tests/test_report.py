import csv
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from rater.report import (
    NoScoredClipsError,
    build_rows,
    export_reports,
    write_html,
)
from rater.rubric import load_rubric

ROOT = Path(__file__).resolve().parents[1]
RUBRIC = load_rubric(ROOT / "rubric.example.json")
CRITERIA = ["naturalness", "clarity", "pronunciation", "fluency"]


def entry(score, reason="ok"):
    return {"score": score, "reason": reason, "rubric_hash": "h", "updated_at": "2026-12-30T09:00:00+08:00"}


def clip(name):
    return {"id": name, "name": name}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_average_and_complete(self):
        progress = {
            "clips": {
                "a.wav": {cid: entry(score) for cid, score in zip(CRITERIA, [4, 4, 5, 4])}
            }
        }
        rows, skipped = build_rows(RUBRIC, [clip("a.wav")], progress)
        self.assertEqual(skipped, 0)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["complete"])
        self.assertEqual(rows[0]["average"], 4.25)

    def test_partial_clip_included_with_blank_average(self):
        progress = {"clips": {"a.wav": {"naturalness": entry(4), "clarity": entry(2)}}}
        rows, skipped = build_rows(RUBRIC, [clip("a.wav")], progress)
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["complete"])
        self.assertIsNone(rows[0]["average"])
        self.assertEqual(rows[0]["scores"], {"naturalness": 4, "clarity": 2})
        self.assertEqual(skipped, 0)

    def test_unscored_clip_excluded_and_counted(self):
        progress = {"clips": {"a.wav": {"naturalness": entry(4)}}}
        rows, skipped = build_rows(RUBRIC, [clip("a.wav"), clip("b.wav")], progress)
        self.assertEqual([r["clip_id"] for r in rows], ["a.wav"])
        self.assertEqual(skipped, 1)

    def test_csv_bom_header_and_rows(self):
        progress = {
            "clips": {
                "a.wav": {cid: entry(score) for cid, score in zip(CRITERIA, [4, 4, 5, 4])},
                "b.wav": {"naturalness": entry(4, 'He said "hello", then left')},
            }
        }
        clips = [clip("a.wav"), clip("b.wav")]
        result = export_reports(self.dir, RUBRIC, clips, progress, now=datetime(2026, 12, 30, 9, 0, 0))
        csv_path = self.dir / result["csv"]
        self.assertEqual(result["csv"], "report_20261230-090000.csv")
        raw = csv_path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        with open(csv_path, encoding="utf-8-sig", newline="") as handle:
            parsed = list(csv.reader(handle))
        self.assertEqual(
            parsed[0],
            [
                "Clip",
                "Naturalness score",
                "Naturalness reason",
                "Clarity score",
                "Clarity reason",
                "Pronunciation score",
                "Pronunciation reason",
                "Fluency score",
                "Fluency reason",
                "Average",
                "Complete",
            ],
        )
        self.assertEqual(parsed[1][0], "a.wav")
        self.assertEqual(parsed[1][1], "4")
        self.assertEqual(parsed[1][9], "4.25")
        self.assertEqual(parsed[1][10], "Yes")
        self.assertEqual(parsed[2][0], "b.wav")
        self.assertEqual(parsed[2][2], 'He said "hello", then left')
        self.assertEqual(parsed[2][9], "")
        self.assertEqual(parsed[2][10], "No")
        self.assertEqual(result["complete"], 1)
        self.assertEqual(result["included"], 2)

    def test_tagalog_text_survives_csv_and_html(self):
        reason = "Malinaw ang pagbigkas, maganda ang daloy."
        progress = {
            "clips": {
                "a.wav": {cid: entry(score, reason) for cid, score in zip(CRITERIA, [4, 4, 4, 4])}
            }
        }
        result = export_reports(self.dir, RUBRIC, [clip("a.wav")], progress, now=datetime(2026, 12, 30, 9, 0, 0))
        csv_text = (self.dir / result["csv"]).read_text(encoding="utf-8-sig")
        self.assertIn(reason, csv_text)
        html_text = (self.dir / result["html"]).read_text(encoding="utf-8")
        self.assertIn(reason, html_text)

    def test_html_escapes_names_and_reasons(self):
        progress = {
            "clips": {
                "a<script>.wav": {cid: entry(score, "<b>bold</b>") for cid, score in zip(CRITERIA, [4, 4, 4, 4])}
            }
        }
        rows, _ = build_rows(RUBRIC, [clip("a<script>.wav")], progress)
        out = self.dir / "report.html"
        write_html(out, RUBRIC, rows, 1, "2026-12-30T09:00:00+08:00")
        html_text = out.read_text(encoding="utf-8")
        self.assertIn("a&lt;script&gt;.wav", html_text)
        self.assertIn("&lt;b&gt;bold&lt;/b&gt;", html_text)
        self.assertNotIn("<script>", html_text)
        self.assertNotIn("<b>bold</b>", html_text)

    def test_two_criterion_rubric_needs_no_code_change(self):
        rubric = {
            "version": 1,
            "criteria": [
                {"id": "a", "name": "Alpha", "definitions": {str(i): "x" for i in range(1, 6)}},
                {"id": "b", "name": "Beta", "definitions": {str(i): "x" for i in range(1, 6)}},
            ],
        }
        progress = {"clips": {"x.wav": {"a": entry(5), "b": entry(3)}}}
        rows, skipped = build_rows(rubric, [clip("x.wav")], progress)
        self.assertEqual(skipped, 0)
        self.assertEqual(rows[0]["average"], 4.0)
        self.assertTrue(rows[0]["complete"])
        result = export_reports(
            self.dir, rubric, [clip("x.wav")], progress, now=datetime(2026, 12, 30, 9, 0, 0)
        )
        header = (self.dir / result["csv"]).read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertIn("Alpha score", header)
        self.assertIn("Beta reason", header)
        html_text = (self.dir / result["html"]).read_text(encoding="utf-8")
        self.assertIn("Alpha", html_text)
        self.assertIn("Beta", html_text)

    def test_no_scored_clips_raises(self):
        with self.assertRaises(NoScoredClipsError):
            export_reports(self.dir, RUBRIC, [clip("a.wav")], {"clips": {}})
        self.assertEqual(list(self.dir.glob("report_*")), [])

    def test_collision_appends_suffix(self):
        progress = {
            "clips": {"a.wav": {cid: entry(4) for cid in CRITERIA}}
        }
        now = datetime(2026, 12, 30, 9, 0, 0)
        first = export_reports(self.dir, RUBRIC, [clip("a.wav")], progress, now=now)
        second = export_reports(self.dir, RUBRIC, [clip("a.wav")], progress, now=now)
        self.assertEqual(first["csv"], "report_20261230-090000.csv")
        self.assertEqual(second["csv"], "report_20261230-090000-2.csv")
        self.assertEqual(second["html"], "report_20261230-090000-2.html")
        self.assertTrue((self.dir / second["html"]).exists())

    def test_parity_cases_match_python(self):
        cases = json.loads((ROOT / "tests" / "parity_cases.json").read_text(encoding="utf-8"))
        rubric = {"version": 1, "criteria": cases["criteria"]}
        for case in cases["cases"]:
            with self.subTest(case=case["name"]):
                progress = {"clips": {"clip.wav": case["scores"]}}
                rows, skipped = build_rows(rubric, [clip("clip.wav")], progress)
                if case.get("skipped"):
                    self.assertEqual(rows, [])
                    self.assertEqual(skipped, 1)
                    continue
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["complete"], case["complete"])
                self.assertEqual(rows[0]["average"], case["average"])


if __name__ == "__main__":
    unittest.main()
