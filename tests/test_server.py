import csv
import json
import re
import socket
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from rater.server import serve
from tests.helpers import make_ctx, make_env


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


class ServerCoreTests(unittest.TestCase):
    def setUp(self):
        self.env = make_env(["b.mp3", "A.wav", "c.m4a", "note.txt", "meta.json"])
        self.base = self.env["base"]

    def tearDown(self):
        self.env["stop"]()

    def test_state_lists_sorted_clips_and_rubric(self):
        status, state = get_json(self.base + "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual([c["id"] for c in state["clips"]], ["A.wav", "b.mp3", "c.m4a"])
        self.assertEqual(state["stats"]["total"], 3)
        self.assertEqual(
            [c["name"] for c in state["rubric"]["criteria"]],
            ["Naturalness", "Clarity", "Pronunciation", "Fluency"],
        )
        self.assertTrue(state["starter_wording"])
        self.assertEqual(state["clips_dir"], str(self.env["clips_dir"]))
        self.assertEqual(state["progress_file"], str(self.env["ctx"].store.path))

    def test_state_starter_wording_flips_after_edit(self):
        rubric_path = self.env["root"] / "rubric.json"
        data = json.loads(rubric_path.read_text(encoding="utf-8"))
        data["criteria"][0]["definitions"]["4"] = "My own wording for four."
        rubric_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        status, state = get_json(self.base + "/api/state")
        self.assertEqual(status, 200)
        self.assertFalse(state["starter_wording"])

    def test_missing_rubric_is_recreated_from_example(self):
        rubric_path = self.env["root"] / "rubric.json"
        rubric_path.unlink()
        status, state = get_json(self.base + "/api/state")
        self.assertEqual(status, 200)
        self.assertTrue(rubric_path.exists())
        self.assertTrue(state["starter_wording"])

    def test_invalid_rubric_returns_422_with_path(self):
        rubric_path = self.env["root"] / "rubric.json"
        data = json.loads(rubric_path.read_text(encoding="utf-8"))
        del data["criteria"][1]["definitions"]["3"]
        rubric_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            get_json(self.base + "/api/state")
        self.assertEqual(cm.exception.code, 422)
        body = json.loads(cm.exception.read().decode("utf-8"))
        self.assertIn("clarity", body["error"])
        self.assertIn('definitions["3"]', body["error"])

    def test_missing_clips_dir_is_empty_not_error(self):
        import shutil

        shutil.rmtree(self.env["clips_dir"])
        status, state = get_json(self.base + "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["clips"], [])
        self.assertEqual(state["stats"]["total"], 0)

    def test_static_routes_and_headers(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "text/html; charset=utf-8")
            self.assertIn(b"Tagalog Clip Rater", response.read())
        with urllib.request.urlopen(self.base + "/static/app.mjs", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "text/javascript; charset=utf-8")

    def test_static_traversal_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.base + "/static/../app.py", timeout=5)
        self.assertEqual(cm.exception.code, 404)

    def test_unknown_api_route_is_404_json(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            get_json(self.base + "/api/nope")
        self.assertEqual(cm.exception.code, 404)
        body = json.loads(cm.exception.read().decode("utf-8"))
        self.assertEqual(body["error"], "Not found")

    def test_state_shows_saved_scores(self):
        self.env["ctx"].store.set_score(
            "A.wav", "naturalness", 4, "Sounds good.", "hash", str(self.env["clips_dir"])
        )
        status, state = get_json(self.base + "/api/state")
        self.assertEqual(status, 200)
        clip = next(c for c in state["clips"] if c["id"] == "A.wav")
        self.assertEqual(clip["scores"]["naturalness"]["score"], 4)
        self.assertEqual(state["stats"]["started"], 1)
        self.assertEqual(state["stats"]["complete"], 0)
        self.assertIn("different rubric wording", state["warning"] or "")

    def test_port_in_use_exits_with_message(self):
        tmp, root, ctx = make_ctx([])
        try:
            blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            blocker.bind(("127.0.0.1", 0))
            blocker.listen(1)
            port = blocker.getsockname()[1]
            with self.assertRaises(SystemExit) as cm:
                serve(ctx, port=port, open_browser=False)
            self.assertIn("is in use", str(cm.exception))
            self.assertIn("--port", str(cm.exception))
            blocker.close()
        finally:
            tmp.cleanup()


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.env = make_env(["A.wav", "clip 1 (raw).wav", "págbigkás.m4a"])
        self.base = self.env["base"]
        self.wav = (self.env["clips_dir"] / "A.wav").read_bytes()

    def tearDown(self):
        self.env["stop"]()

    def audio_url(self, name):
        return self.base + "/api/audio/" + urllib.parse.quote(name)

    def test_full_get_returns_file_and_mime(self):
        with urllib.request.urlopen(self.audio_url("A.wav"), timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "audio/wav")
            self.assertEqual(response.headers.get("Accept-Ranges"), "bytes")
            self.assertEqual(response.read(), self.wav)

    def test_range_returns_206_and_slice(self):
        request = urllib.request.Request(self.audio_url("A.wav"), headers={"Range": "bytes=0-99"})
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), self.wav[:100])
            self.assertEqual(
                response.headers.get("Content-Range"), f"bytes 0-99/{len(self.wav)}"
            )

    def test_open_ended_range_returns_tail(self):
        request = urllib.request.Request(self.audio_url("A.wav"), headers={"Range": "bytes=100-"})
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), self.wav[100:])

    def test_range_beyond_eof_returns_416(self):
        request = urllib.request.Request(
            self.audio_url("A.wav"), headers={"Range": f"bytes={len(self.wav) + 10}-"}
        )
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(cm.exception.code, 416)
        self.assertEqual(
            cm.exception.headers.get("Content-Range"), f"bytes */{len(self.wav)}"
        )

    def test_suffix_range_is_416(self):
        request = urllib.request.Request(self.audio_url("A.wav"), headers={"Range": "bytes=-50"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(cm.exception.code, 416)

    def test_multi_range_is_416(self):
        request = urllib.request.Request(
            self.audio_url("A.wav"), headers={"Range": "bytes=0-1,5-6"}
        )
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(cm.exception.code, 416)
        self.assertEqual(
            cm.exception.headers.get("Content-Range"), f"bytes */{len(self.wav)}"
        )

    def test_head_has_no_body_and_correct_length(self):
        request = urllib.request.Request(self.audio_url("A.wav"), method="HEAD")
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Length"), str(len(self.wav)))
            self.assertEqual(response.read(), b"")

    def test_spaces_parentheses_and_unicode_ids(self):
        with urllib.request.urlopen(self.audio_url("clip 1 (raw).wav"), timeout=5) as response:
            self.assertEqual(response.status, 200)
        with urllib.request.urlopen(self.audio_url("págbigkás.m4a"), timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "audio/mp4")

    def test_traversal_and_unknown_ids_are_404(self):
        for bad in ("../app.py", "..%2Fapp.py", "nope.wav"):
            with self.subTest(bad=bad):
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(self.base + "/api/audio/" + bad, timeout=5)
                self.assertEqual(cm.exception.code, 404)


def send_json(base, method, path, payload=None, headers=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(base + path, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


class ScoreApiTests(unittest.TestCase):
    def setUp(self):
        self.env = make_env(["A.wav", "B.wav"])
        self.base = self.env["base"]
        self.port = urllib.parse.urlparse(self.base).port
        self.progress = self.env["ctx"].store.path
        self.put_headers = {"Content-Type": "application/json"}

    def tearDown(self):
        self.env["stop"]()

    def put(self, payload, headers=None, raw=None):
        if raw is not None:
            request = urllib.request.Request(
                self.base + "/api/score",
                data=raw,
                method="PUT",
                headers=headers if headers is not None else self.put_headers,
            )
            try:
                with urllib.request.urlopen(request, timeout=5) as response:
                    return response.status, json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read().decode("utf-8"))
        merged = dict(self.put_headers)
        merged.update(headers or {})
        return send_json(self.base, "PUT", "/api/score", payload, merged)

    def test_valid_put_shows_in_state_and_disk(self):
        status, body = self.put(
            {"clip_id": "A.wav", "criterion_id": "naturalness", "score": 4, "reason": "Sounds good."}
        )
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["score"], 4)
        self.assertEqual(body["reason"], "Sounds good.")
        self.assertEqual(body["rubric_hash"], self.env["ctx"].store.load(str(self.env["clips_dir"]))["clips"]["A.wav"]["naturalness"]["rubric_hash"])
        status, state = send_json(self.base, "GET", "/api/state")
        clip = next(c for c in state["clips"] if c["id"] == "A.wav")
        self.assertEqual(clip["scores"]["naturalness"]["score"], 4)
        saved = json.loads(self.progress.read_text(encoding="utf-8"))
        self.assertEqual(saved["clips"]["A.wav"]["naturalness"]["score"], 4)

    def test_second_put_overwrites(self):
        payload = {"clip_id": "A.wav", "criterion_id": "clarity", "score": 2, "reason": "Muddy."}
        self.put(payload)
        payload.update({"score": 5, "reason": "Very clear."})
        status, body = self.put(payload)
        self.assertEqual(status, 200)
        self.assertEqual(body["score"], 5)
        saved = json.loads(self.progress.read_text(encoding="utf-8"))
        self.assertEqual(saved["clips"]["A.wav"]["clarity"]["reason"], "Very clear.")

    def test_fresh_context_sees_saved_value(self):
        from rater.server import RaterContext, build_state

        self.put({"clip_id": "A.wav", "criterion_id": "fluency", "score": 3, "reason": "Some pauses."})
        fresh = RaterContext.create(self.env["root"])
        state = build_state(fresh)
        clip = next(c for c in state["clips"] if c["id"] == "A.wav")
        self.assertEqual(clip["scores"]["fluency"]["score"], 3)

    def test_delete_removes_and_is_idempotent(self):
        self.put({"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "Clear."})
        status, body = send_json(
            self.base,
            "DELETE",
            "/api/score?clip_id=A.wav&criterion_id=clarity",
        )
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        saved = json.loads(self.progress.read_text(encoding="utf-8"))
        self.assertNotIn("A.wav", saved["clips"])
        status, _ = send_json(
            self.base, "DELETE", "/api/score?clip_id=A.wav&criterion_id=clarity"
        )
        self.assertEqual(status, 200)

    def test_invalid_payloads_leave_progress_untouched(self):
        self.put({"clip_id": "A.wav", "criterion_id": "clarity", "score": 3, "reason": "ok"})
        before = self.progress.read_bytes()
        cases = [
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 0, "reason": "ok"},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 6, "reason": "ok"},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": "4", "reason": "ok"},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": True, "reason": "ok"},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4.0, "reason": "ok"},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": ""},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "   "},
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "x" * 201},
            {"clip_id": "nope.wav", "criterion_id": "clarity", "score": 4, "reason": "ok"},
            {"clip_id": "A.wav", "criterion_id": "nope", "score": 4, "reason": "ok"},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                status, body = self.put(payload)
                self.assertEqual(status, 400)
                self.assertIn("error", body)
        self.assertEqual(self.progress.read_bytes(), before)

    def test_error_messages_are_specific(self):
        status, body = self.put({"clip_id": "nope", "criterion_id": "clarity", "score": 4, "reason": "ok"})
        self.assertEqual((status, body["error"]), (400, "unknown clip_id"))
        status, body = self.put({"clip_id": "A.wav", "criterion_id": "nope", "score": 4, "reason": "ok"})
        self.assertEqual((status, body["error"]), (400, "unknown criterion_id"))
        status, body = self.put({"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": " "})
        self.assertEqual((status, body["error"]), (400, "reason is required"))
        status, body = self.put({"clip_id": "A.wav", "criterion_id": "clarity", "score": 9, "reason": "ok"})
        self.assertEqual((status, body["error"]), (400, "score must be an integer 1-5"))
        status, body = self.put({"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "x" * 201})
        self.assertEqual((status, body["error"]), (400, "reason is too long"))

    def test_reason_of_exactly_200_chars_is_accepted(self):
        status, body = self.put(
            {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "y" * 200}
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(body["reason"]), 200)

    def test_two_criterion_rubric_via_api(self):
        rubric = {
            "version": 1,
            "criteria": [
                {"id": "alpha", "name": "Alpha", "definitions": {str(i): "d" for i in range(1, 6)}},
                {"id": "beta", "name": "Beta", "definitions": {str(i): "d" for i in range(1, 6)}},
            ],
        }
        (self.env["root"] / "rubric.json").write_text(json.dumps(rubric, indent=2), encoding="utf-8")
        status, state = send_json(self.base, "GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual([c["id"] for c in state["rubric"]["criteria"]], ["alpha", "beta"])
        status, _ = self.put({"clip_id": "A.wav", "criterion_id": "alpha", "score": 5, "reason": "good"})
        self.assertEqual(status, 200)
        status, _ = self.put({"clip_id": "A.wav", "criterion_id": "beta", "score": 3, "reason": "okay"})
        self.assertEqual(status, 200)
        _, state = send_json(self.base, "GET", "/api/state")
        clip = next(c for c in state["clips"] if c["id"] == "A.wav")
        self.assertEqual(set(clip["scores"]), {"alpha", "beta"})
        self.assertEqual(state["stats"]["complete"], 1)

    def test_malformed_json_is_400(self):
        status, body = self.put(None, raw=b"{not json")
        self.assertEqual(status, 400)
        self.assertIn("valid JSON", body["error"])

    def test_oversized_body_is_413(self):
        payload = {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "x" * 9000}
        status, body = self.put(payload)
        self.assertEqual(status, 413)
        self.assertIn("too large", body["error"])

    def test_origin_rules(self):
        payload = {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "ok"}
        status, _ = self.put(payload, headers={"Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(status, 200)
        status, _ = self.put(payload)  # no Origin
        self.assertEqual(status, 200)
        before = self.progress.read_bytes()
        status, body = self.put(payload, headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("Origin", body["error"])
        self.assertEqual(self.progress.read_bytes(), before)
        status, _ = send_json(
            self.base,
            "DELETE",
            "/api/score?clip_id=A.wav&criterion_id=clarity",
            headers={"Origin": f"http://localhost:{self.port}"},
        )
        self.assertEqual(status, 200)

    def test_content_type_rules(self):
        payload = {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "ok"}
        request = urllib.request.Request(
            self.base + "/api/score", data=json.dumps(payload).encode(), method="PUT"
        )
        try:
            urllib.request.urlopen(request, timeout=5)
            status = 200
        except urllib.error.HTTPError as exc:
            status = exc.code
        self.assertEqual(status, 400)
        self.put(payload)
        status, _ = send_json(
            self.base, "DELETE", "/api/score?clip_id=A.wav&criterion_id=clarity"
        )
        self.assertEqual(status, 200)

    def test_rubric_wording_warning(self):
        payload = {"clip_id": "A.wav", "criterion_id": "clarity", "score": 4, "reason": "ok"}
        status, _ = self.put(payload)
        self.assertEqual(status, 200)
        _, state = send_json(self.base, "GET", "/api/state")
        self.assertIsNone(state["warning"])
        rubric_path = self.env["root"] / "rubric.json"
        data = json.loads(rubric_path.read_text(encoding="utf-8"))
        data["criteria"][1]["definitions"]["4"] = "My own clarity wording for four."
        rubric_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        _, state = send_json(self.base, "GET", "/api/state")
        self.assertIn("different rubric wording", state["warning"] or "")
        self.assertFalse(state["starter_wording"])

    def test_state_filters_stale_and_invalid_entries(self):
        from rater.rubric import load_rubric, rubric_hash

        rubric = load_rubric(self.env["root"] / "rubric.json")
        hashes = {c["id"]: rubric_hash(c) for c in rubric["criteria"]}
        progress = {
            "version": 1,
            "clips_dir": str(self.env["clips_dir"]),
            "updated_at": "2026-12-30T09:00:00+08:00",
            "clips": {
                "A.wav": {
                    "naturalness": {"score": 4, "reason": "", "rubric_hash": hashes["naturalness"], "updated_at": "x"},
                    "clarity": {"score": 3, "reason": "ok", "rubric_hash": hashes["clarity"], "updated_at": "x"},
                    "stale_criterion": {"score": 5, "reason": "ok", "rubric_hash": "deadbeef", "updated_at": "x"},
                },
                "B.wav": {
                    "stale_criterion": {"score": 5, "reason": "ok", "rubric_hash": "deadbeef", "updated_at": "x"},
                },
            },
        }
        self.progress.parent.mkdir(parents=True, exist_ok=True)
        self.progress.write_text(json.dumps(progress), encoding="utf-8")
        status, state = send_json(self.base, "GET", "/api/state")
        self.assertEqual(status, 200)
        a = next(c for c in state["clips"] if c["id"] == "A.wav")
        b = next(c for c in state["clips"] if c["id"] == "B.wav")
        self.assertEqual(set(a["scores"]), {"clarity"})
        self.assertEqual(b["scores"], {})
        self.assertEqual(state["stats"]["started"], 1)
        self.assertEqual(state["stats"]["complete"], 0)
        self.assertIsNone(state["warning"])

    def test_corrupt_progress_warning_reaches_state(self):
        self.progress.parent.mkdir(parents=True, exist_ok=True)
        self.progress.write_text("{broken", encoding="utf-8")
        status, state = send_json(self.base, "GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertIn("backed up", state["warning"] or "")
        self.assertEqual(len(list(self.progress.parent.glob("progress.corrupt-*"))), 1)

    def test_corrupt_warning_survives_a_save(self):
        self.progress.parent.mkdir(parents=True, exist_ok=True)
        self.progress.write_text("{broken", encoding="utf-8")
        self.env["ctx"].store.set_score(
            "A.wav", "clarity", 3, "ok", "h", str(self.env["clips_dir"])
        )
        status, state = send_json(self.base, "GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertIn("backed up", state["warning"] or "")


class ExportApiTests(unittest.TestCase):
    def setUp(self):
        self.env = make_env(["a.wav", "b.wav", "c.wav", "d.wav"])
        self.base = self.env["base"]
        self.store = self.env["ctx"].store
        self.clips_dir = str(self.env["clips_dir"])
        for criterion in ("naturalness", "clarity", "pronunciation", "fluency"):
            self.store.set_score("a.wav", criterion, 4, "ok", "h", self.clips_dir)
        self.store.set_score("b.wav", "naturalness", 3, "ok", "h", self.clips_dir)

    def tearDown(self):
        self.env["stop"]()

    def post_export(self):
        return send_json(
            self.base, "POST", "/api/export", {}, {"Content-Type": "application/json"}
        )

    def test_export_writes_csv_and_html_with_partial(self):
        status, body = self.post_export()
        self.assertEqual(status, 200)
        self.assertEqual(body["included"], 2)
        self.assertEqual(body["skipped"], 2)
        self.assertEqual(body["complete"], 1)
        self.assertRegex(body["csv"], r"^report_[0-9]{8}-[0-9]{6}\.csv$")
        self.assertRegex(body["html"], r"^report_[0-9]{8}-[0-9]{6}\.html$")
        csv_path = self.env["exports_dir"] / body["csv"]
        html_path = self.env["exports_dir"] / body["html"]
        self.assertTrue(csv_path.exists())
        self.assertTrue(html_path.exists())
        with open(csv_path, encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(len(rows), 3)
        by_clip = {row[0]: row for row in rows[1:]}
        self.assertEqual(by_clip["a.wav"][-2], "4.00")
        self.assertEqual(by_clip["a.wav"][-1], "Yes")
        self.assertEqual(by_clip["b.wav"][-2], "")
        self.assertEqual(by_clip["b.wav"][-1], "No")
        html_text = html_path.read_text(encoding="utf-8")
        self.assertIn("a.wav", html_text)
        self.assertIn("b.wav", html_text)
        self.assertNotIn("c.wav", html_text)
        self.assertNotIn("d.wav", html_text)

    def test_download_headers(self):
        status, body = self.post_export()
        self.assertEqual(status, 200)
        with urllib.request.urlopen(self.base + "/exports/" + body["csv"], timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Type"), "text/csv; charset=utf-8")
            disposition = response.headers.get("Content-Disposition", "")
            self.assertIn("attachment", disposition)
            self.assertIn(body["csv"], disposition)
        with urllib.request.urlopen(self.base + "/exports/" + body["html"], timeout=5) as response:
            self.assertEqual(response.headers.get("Content-Type"), "text/html; charset=utf-8")
            self.assertIn("attachment", response.headers.get("Content-Disposition", ""))

    def test_none_scored_is_409_and_writes_no_file(self):
        env = make_env(["x.wav"])
        try:
            before = sorted(p.name for p in env["exports_dir"].iterdir())
            status, body = send_json(
                env["base"], "POST", "/api/export", {}, {"Content-Type": "application/json"}
            )
            self.assertEqual(status, 409)
            self.assertEqual(body["error"], "No scored clips to export.")
            self.assertEqual(sorted(p.name for p in env["exports_dir"].iterdir()), before)
        finally:
            env["stop"]()

    def test_bad_export_names_are_404(self):
        status, _ = self.post_export()
        self.assertEqual(status, 200)
        for bad in (
            "..%2Fdata%2Fprogress.json",
            "not-a-report.txt",
            "report_20261230-090000.exe",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(self.base + "/exports/" + bad, timeout=5)
                self.assertEqual(cm.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
