"""Progress persistence: one JSON file per clips folder, atomic writes."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path


class ScoreError(ValueError):
    """A score or reason does not meet the store contract."""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def progress_path(data_dir, clips_dir) -> Path:
    """Per-clips-folder progress file: data/progress-<sha1(normcase(abspath))[:8]>.json."""
    norm = os.path.normcase(os.path.abspath(str(clips_dir)))
    digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:8]
    return Path(data_dir) / f"progress-{digest}.json"


class ProgressStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.warning: str | None = None

    def _empty(self, clips_dir=None) -> dict:
        return {
            "version": 1,
            "clips_dir": str(clips_dir) if clips_dir is not None else "",
            "updated_at": now_iso(),
            "clips": {},
        }

    def _backup_corrupt(self) -> Path | None:
        try:
            if not self.path.exists():
                return None
        except OSError:
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.path.parent / f"progress.corrupt-{stamp}.json"
        n = 2
        while backup.exists():
            backup = self.path.parent / f"progress.corrupt-{stamp}-{n}.json"
            n += 1
        last_error: PermissionError | None = None
        for attempt in range(4):
            try:
                os.replace(self.path, backup)
                return backup
            except PermissionError as exc:
                last_error = exc
                if attempt < 3:
                    time.sleep(0.05)
        assert last_error is not None
        raise last_error

    def _read_unlocked(self, clips_dir=None):
        if not self.path.exists():
            return self._empty(clips_dir), None
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError) as exc:
            backup = self._backup_corrupt()
            warning = f"Progress file was unreadable and was backed up to {backup.name if backup else 'nowhere'}: {exc}"
            return self._empty(clips_dir), warning
        if (
            not isinstance(data, dict)
            or data.get("version") != 1
            or not isinstance(data.get("clips"), dict)
            or any(not isinstance(v, dict) for v in data["clips"].values())
            or any(
                not isinstance(entries, dict)
                for clip in data["clips"].values()
                for entries in clip.values()
            )
        ):
            backup = self._backup_corrupt()
            warning = f"Progress file had an unsupported shape and was backed up to {backup.name if backup else 'nowhere'}."
            return self._empty(clips_dir), warning
        if clips_dir is not None:
            data.setdefault("clips_dir", str(clips_dir))
        return data, None

    def _write_unlocked(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

        last_error: PermissionError | None = None
        for attempt in range(4):  # initial try + 3 retries
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError as exc:
                last_error = exc
                if attempt < 3:
                    time.sleep(0.05)
        try:
            os.remove(tmp)
        except OSError:
            pass
        assert last_error is not None
        raise last_error

    def load(self, clips_dir=None) -> dict:
        with self.lock:
            data, warning = self._read_unlocked(clips_dir)
            if warning:
                self.warning = warning
            return data

    def set_score(
        self,
        clip_id,
        criterion_id,
        score,
        reason,
        rubric_hash: str = "",
        clips_dir=None,
    ) -> dict:
        if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
            raise ScoreError("score must be an integer 1-5")
        if not isinstance(reason, str):
            raise ScoreError("reason is required")
        reason = " ".join(reason.split())
        if not reason:
            raise ScoreError("reason is required")
        if len(reason) > 200:
            raise ScoreError("reason is too long")
        if not isinstance(clip_id, str) or not clip_id:
            raise ScoreError("clip_id is required")
        if not isinstance(criterion_id, str) or not criterion_id:
            raise ScoreError("criterion_id is required")

        with self.lock:
            data, _warning = self._read_unlocked(clips_dir)
            if _warning:
                self.warning = _warning
            clip = data["clips"].setdefault(clip_id, {})
            if not isinstance(clip, dict):
                clip = data["clips"][clip_id] = {}
            stamp = now_iso()
            entry = {
                "score": score,
                "reason": reason,
                "rubric_hash": rubric_hash,
                "updated_at": stamp,
            }
            clip[criterion_id] = entry
            data["updated_at"] = stamp
            if clips_dir is not None:
                data["clips_dir"] = str(clips_dir)
            self._write_unlocked(data)
            return dict(entry)

    def clear_score(self, clip_id, criterion_id, clips_dir=None) -> None:
        with self.lock:
            data, _warning = self._read_unlocked(clips_dir)
            if _warning:
                self.warning = _warning
            clip = data["clips"].get(clip_id)
            if not isinstance(clip, dict) or criterion_id not in clip:
                return
            del clip[criterion_id]
            if not clip:
                del data["clips"][clip_id]
            data["updated_at"] = now_iso()
            self._write_unlocked(data)
