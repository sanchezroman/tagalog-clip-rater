import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from rater.store import ProgressStore, ScoreError, progress_path


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.clips_dir = self.dir / "clips"
        self.clips_dir.mkdir()
        self.path = progress_path(self.dir / "data", self.clips_dir)
        self.store = ProgressStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fresh_load_is_empty(self):
        data = self.store.load(str(self.clips_dir))
        self.assertEqual(data["clips"], {})
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["clips_dir"], str(self.clips_dir))
        self.assertFalse(self.path.exists())

    def test_set_and_reload_round_trip(self):
        entry = self.store.set_score("a.wav", "naturalness", 4, "Sounds right.", "abc123", str(self.clips_dir))
        self.assertEqual(entry["score"], 4)
        self.assertEqual(entry["reason"], "Sounds right.")
        self.assertEqual(entry["rubric_hash"], "abc123")
        self.assertTrue(entry["updated_at"])

        again = ProgressStore(self.path).load(str(self.clips_dir))
        saved = again["clips"]["a.wav"]["naturalness"]
        self.assertEqual(saved["score"], 4)
        self.assertEqual(saved["reason"], "Sounds right.")
        self.assertEqual(saved["rubric_hash"], "abc123")
        self.assertEqual(again["clips_dir"], str(self.clips_dir))

    def test_overwrite_updates_score_reason_and_hash(self):
        self.store.set_score("a.wav", "clarity", 2, "Muddy.", "h1", str(self.clips_dir))
        self.store.set_score("a.wav", "clarity", 5, "Very clear.", "h2", str(self.clips_dir))
        saved = self.store.load(str(self.clips_dir))["clips"]["a.wav"]["clarity"]
        self.assertEqual((saved["score"], saved["reason"], saved["rubric_hash"]), (5, "Very clear.", "h2"))

    def test_rejects_bad_scores(self):
        for bad in (0, 6, True, False, "4", 4.0, None):
            with self.assertRaises(ScoreError, msg=repr(bad)):
                self.store.set_score("a.wav", "clarity", bad, "reason", "", str(self.clips_dir))
        self.assertFalse(self.path.exists())

    def test_rejects_empty_and_long_reasons(self):
        for bad in ("", "   ", "\n\t"):
            with self.assertRaises(ScoreError, msg=repr(bad)):
                self.store.set_score("a.wav", "clarity", 3, bad, "", str(self.clips_dir))
        with self.assertRaises(ScoreError):
            self.store.set_score("a.wav", "clarity", 3, "x" * 201, "", str(self.clips_dir))
        self.assertFalse(self.path.exists())

    def test_collapses_whitespace_in_reason(self):
        entry = self.store.set_score("a.wav", "fluency", 4, "  Smooth \n\t flow  ", "", str(self.clips_dir))
        self.assertEqual(entry["reason"], "Smooth flow")

    def test_clear_removes_entry_and_empty_clip(self):
        self.store.set_score("a.wav", "clarity", 4, "Clear.", "", str(self.clips_dir))
        self.store.set_score("a.wav", "fluency", 3, "Some pauses.", "", str(self.clips_dir))
        self.store.clear_score("a.wav", "clarity", str(self.clips_dir))
        data = self.store.load(str(self.clips_dir))
        self.assertNotIn("clarity", data["clips"]["a.wav"])
        self.assertIn("fluency", data["clips"]["a.wav"])
        self.store.clear_score("a.wav", "fluency", str(self.clips_dir))
        self.assertEqual(self.store.load(str(self.clips_dir))["clips"], {})

    def test_clear_absent_is_noop(self):
        self.store.clear_score("missing.wav", "clarity", str(self.clips_dir))
        self.assertFalse(self.path.exists())

    def test_corrupt_json_is_backed_up(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("{broken", encoding="utf-8")
        store = ProgressStore(self.path)
        data = store.load(str(self.clips_dir))
        self.assertEqual(data["clips"], {})
        self.assertIn("backed up", store.warning or "")
        self.assertFalse(self.path.exists())
        backups = list(self.path.parent.glob("progress.corrupt-*"))
        self.assertEqual(len(backups), 1)
        self.assertTrue(backups[0].name.startswith("progress.corrupt-"))

    def test_wrong_version_is_backed_up(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"version": 2, "clips": {}}), encoding="utf-8")
        store = ProgressStore(self.path)
        data = store.load(str(self.clips_dir))
        self.assertEqual(data["clips"], {})
        self.assertIn("unsupported shape", store.warning or "")
        self.assertEqual(len(list(self.path.parent.glob("progress.corrupt-*"))), 1)

    def test_clips_not_object_is_backed_up(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"version": 1, "clips": []}), encoding="utf-8")
        store = ProgressStore(self.path)
        store.load(str(self.clips_dir))
        self.assertIn("unsupported shape", store.warning or "")

    def test_no_tmp_file_remains_after_save(self):
        self.store.set_score("a.wav", "clarity", 3, "ok", "", str(self.clips_dir))
        leftovers = list(self.path.parent.glob("*.tmp"))
        self.assertEqual(leftovers, [])

    def test_replace_permission_error_is_retried(self):
        real_replace = os.replace
        calls = {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise PermissionError("locked by scanner")
            return real_replace(src, dst)

        with mock.patch("rater.store.os.replace", side_effect=flaky):
            self.store.set_score("a.wav", "clarity", 3, "ok", "", str(self.clips_dir))
        self.assertEqual(calls["n"], 3)
        self.assertTrue(self.path.exists())
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_concurrent_writes_do_not_lose_entries(self):
        def work(i):
            for j in range(25):
                self.store.set_score(f"clip-{i}-{j}", "naturalness", 3, "ok", "", str(self.clips_dir))

        threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["clips"]), 200)
        for i in range(8):
            for j in range(25):
                self.assertIn(f"clip-{i}-{j}", data["clips"])

    def test_different_clips_dirs_give_different_paths(self):
        other = self.dir / "other_clips"
        other.mkdir()
        self.assertNotEqual(progress_path(self.dir / "data", self.clips_dir), progress_path(self.dir / "data", other))


if __name__ == "__main__":
    unittest.main()
