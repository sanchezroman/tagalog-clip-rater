"""Local HTTP server: static frontend, state, audio, score API, exports."""

from __future__ import annotations

import json
import re
import shutil
import sys
import threading
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .report import NoScoredClipsError, export_reports
from .rubric import RubricError, load_rubric, rubric_hash, same_as_example
from .store import ProgressStore, ScoreError, progress_path

EXPORT_RE = re.compile(r"^report_[0-9]{8}-[0-9]{6}(-[0-9]+)?\.(csv|html)\Z")

STATIC_MIME = {
    "app.mjs": "text/javascript; charset=utf-8",
    "core.mjs": "text/javascript; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
}
AUDIO_MIME = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
}


@dataclass
class RaterContext:
    root: Path
    clips_dir: Path
    data_dir: Path
    exports_dir: Path
    rubric_path: Path
    example_rubric_path: Path
    web_dir: Path
    store: ProgressStore

    @classmethod
    def create(cls, root, clips_dir=None) -> "RaterContext":
        root = Path(root).resolve()
        clips = Path(clips_dir).resolve() if clips_dir is not None else (root / "clips")
        data_dir = root / "data"
        store = ProgressStore(progress_path(data_dir, clips))
        return cls(
            root=root,
            clips_dir=clips,
            data_dir=data_dir,
            exports_dir=root / "exports",
            rubric_path=root / "rubric.json",
            example_rubric_path=root / "rubric.example.json",
            web_dir=root / "web",
            store=store,
        )


def ensure_rubric(ctx: RaterContext) -> None:
    if ctx.rubric_path.exists():
        return
    if ctx.example_rubric_path.exists():
        shutil.copyfile(ctx.example_rubric_path, ctx.rubric_path)
        return
    raise RubricError(
        f"rubric.json is missing and no rubric.example.json was found in {ctx.root}"
    )


def starter_wording(ctx: RaterContext, rubric: dict) -> bool:
    try:
        example = load_rubric(ctx.example_rubric_path)
    except RubricError:
        return False
    return same_as_example(rubric, example)


def list_clips(clips_dir) -> list[dict]:
    try:
        entries = list(Path(clips_dir).iterdir())
    except OSError:
        return []
    clips = []
    for path in entries:
        try:
            if not path.is_file() or path.suffix.lower() not in AUDIO_MIME:
                continue
        except OSError:
            continue
        clips.append({"id": path.name, "name": path.name})
    clips.sort(key=lambda item: item["name"].casefold())
    return clips


def entry_ok(entry) -> bool:
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("score"), int)
        and not isinstance(entry.get("score"), bool)
        and 1 <= entry["score"] <= 5
        and isinstance(entry.get("reason"), str)
        and bool(entry["reason"].strip())
    )


def build_state(ctx: RaterContext) -> dict:
    ensure_rubric(ctx)
    rubric = load_rubric(ctx.rubric_path)
    clips = list_clips(ctx.clips_dir)
    progress = ctx.store.load(str(ctx.clips_dir))
    warnings = []
    if ctx.store.warning:
        warnings.append(ctx.store.warning)

    saved_clips = progress.get("clips", {})
    current_hashes = {c["id"]: rubric_hash(c) for c in rubric["criteria"]}
    changed = 0
    for entries in saved_clips.values():
        if not isinstance(entries, dict):
            continue
        for criterion_id, entry in entries.items():
            if criterion_id in current_hashes and isinstance(entry, dict):
                if entry.get("rubric_hash") != current_hashes[criterion_id]:
                    changed += 1
    if changed:
        if changed == 1:
            warnings.append("1 saved score was made with different rubric wording.")
        else:
            warnings.append(f"{changed} saved scores were made with different rubric wording.")

    total = len(clips)
    complete = 0
    started = 0
    for clip in clips:
        saved = saved_clips.get(clip["id"])
        scores = {}
        if isinstance(saved, dict):
            for criterion in rubric["criteria"]:
                entry = saved.get(criterion["id"])
                if entry_ok(entry):
                    scores[criterion["id"]] = dict(entry)
        clip["scores"] = scores
        if scores:
            started += 1
        if rubric["criteria"] and all(c["id"] in scores for c in rubric["criteria"]):
            complete += 1

    return {
        "rubric": rubric,
        "clips": clips,
        "stats": {"total": total, "complete": complete, "started": started},
        "clips_dir": str(ctx.clips_dir),
        "progress_file": str(ctx.store.path),
        "starter_wording": starter_wording(ctx, rubric),
        "warning": " ".join(warnings) if warnings else None,
    }


def make_handler(ctx: RaterContext):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "TagalogClipRater/1.0"

        def log_message(self, format, *args):  # noqa: A002
            return

        def _send_bytes(self, status, body: bytes, content_type: str, extra=None):
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                for key, value in (extra or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass

        def _send_json(self, status, payload, extra=None):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, body, "application/json; charset=utf-8", extra)

        def _serve_file(self, path: Path, content_type: str, extra=None):
            try:
                data = path.read_bytes()
            except OSError:
                self._send_json(404, {"error": "Not found"})
                return
            self._send_bytes(200, data, content_type, extra)

        def do_HEAD(self):
            self._handle_get()

        def _origin_allowed(self) -> bool:
            origin = self.headers.get("Origin")
            if origin is None:
                return True
            port = self.server.server_address[1]
            return origin in (
                f"http://127.0.0.1:{port}",
                f"http://localhost:{port}",
            )

        def _current_rubric(self):
            try:
                ensure_rubric(ctx)
                return load_rubric(ctx.rubric_path)
            except RubricError as exc:
                self._send_json(422, {"error": str(exc)})
                return None

        def _drain_body(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if 0 < length <= 1_000_000:
                self.rfile.read(length)
            elif length > 1_000_000:
                self.close_connection = True

        def _read_json_body(self):
            length_header = self.headers.get("Content-Length")
            try:
                length = int(length_header) if length_header else 0
            except ValueError:
                self._send_json(400, {"error": "invalid Content-Length"})
                return None
            if length > 8192:
                if length <= 1_000_000:
                    self.rfile.read(length)
                self._send_json(413, {"error": "request body is too large"})
                self.close_connection = True
                return None
            raw = self.rfile.read(length) if length else b""
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "body must be valid JSON"})
                return None
            if not isinstance(data, dict):
                self._send_json(400, {"error": "body must be a JSON object"})
                return None
            return data

        def do_PUT(self):
            path = urlparse(self.path).path
            if path != "/api/score":
                self._send_json(404, {"error": "Not found"})
                return
            if not self._origin_allowed():
                self._drain_body()
                self._send_json(403, {"error": "Origin not allowed"})
                return
            content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if content_type != "application/json":
                self._drain_body()
                self._send_json(400, {"error": "Content-Type must be application/json"})
                return
            data = self._read_json_body()
            if data is None:
                return
            rubric = self._current_rubric()
            if rubric is None:
                return

            clip_id = data.get("clip_id")
            criterion_id = data.get("criterion_id")
            score = data.get("score")
            reason = data.get("reason")
            clip_ids = [clip["id"] for clip in list_clips(ctx.clips_dir)]
            if not isinstance(clip_id, str) or clip_id not in clip_ids:
                self._send_json(400, {"error": "unknown clip_id"})
                return
            criterion = next(
                (c for c in rubric["criteria"] if c["id"] == criterion_id), None
            )
            if criterion is None:
                self._send_json(400, {"error": "unknown criterion_id"})
                return
            if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
                self._send_json(400, {"error": "score must be an integer 1-5"})
                return
            if not isinstance(reason, str) or not " ".join(reason.split()):
                self._send_json(400, {"error": "reason is required"})
                return
            normalized = " ".join(reason.split())
            if len(normalized) > 200:
                self._send_json(400, {"error": "reason is too long"})
                return
            try:
                entry = ctx.store.set_score(
                    clip_id,
                    criterion_id,
                    score,
                    normalized,
                    rubric_hash(criterion),
                    str(ctx.clips_dir),
                )
            except ScoreError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(
                200,
                {
                    "ok": True,
                    "clip_id": clip_id,
                    "criterion_id": criterion_id,
                    "score": entry["score"],
                    "reason": entry["reason"],
                    "rubric_hash": entry["rubric_hash"],
                    "updated_at": entry["updated_at"],
                },
            )

        def do_DELETE(self):
            parsed = urlparse(self.path)
            if parsed.path != "/api/score":
                self._send_json(404, {"error": "Not found"})
                return
            self._drain_body()
            if not self._origin_allowed():
                self._send_json(403, {"error": "Origin not allowed"})
                return
            rubric = self._current_rubric()
            if rubric is None:
                return
            query = parse_qs(parsed.query)
            clip_id = (query.get("clip_id") or [""])[0]
            criterion_id = (query.get("criterion_id") or [""])[0]
            clip_ids = [clip["id"] for clip in list_clips(ctx.clips_dir)]
            if not clip_id or clip_id not in clip_ids:
                self._send_json(400, {"error": "unknown clip_id"})
                return
            if not any(c["id"] == criterion_id for c in rubric["criteria"]):
                self._send_json(400, {"error": "unknown criterion_id"})
                return
            ctx.store.clear_score(clip_id, criterion_id, str(ctx.clips_dir))
            self._send_json(200, {"ok": True})

        def do_POST(self):
            path = urlparse(self.path).path
            if path != "/api/export":
                self._send_json(404, {"error": "Not found"})
                return
            if not self._origin_allowed():
                self._drain_body()
                self._send_json(403, {"error": "Origin not allowed"})
                return
            content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if content_type != "application/json":
                self._drain_body()
                self._send_json(400, {"error": "Content-Type must be application/json"})
                return
            self._drain_body()
            try:
                ensure_rubric(ctx)
                rubric = load_rubric(ctx.rubric_path)
            except RubricError as exc:
                self._send_json(422, {"error": str(exc)})
                return
            clips = list_clips(ctx.clips_dir)
            progress = ctx.store.load(str(ctx.clips_dir))
            try:
                result = export_reports(ctx.exports_dir, rubric, clips, progress)
            except NoScoredClipsError:
                self._send_json(409, {"error": "No scored clips to export."})
                return
            self._send_json(200, result)

        def do_GET(self):
            self._handle_get()

        def _handle_get(self):
            path = urlparse(self.path).path
            if path == "/":
                self._serve_file(ctx.web_dir / "index.html", "text/html; charset=utf-8")
                return
            if path.startswith("/static/"):
                name = unquote(path[len("/static/"):])
                content_type = STATIC_MIME.get(name)
                if content_type is None:
                    self._send_json(404, {"error": "Not found"})
                    return
                self._serve_file(ctx.web_dir / name, content_type)
                return
            if path == "/api/state":
                try:
                    state = build_state(ctx)
                except RubricError as exc:
                    self._send_json(422, {"error": str(exc)})
                    return
                self._send_json(200, state)
                return
            if path.startswith("/api/audio/"):
                self._serve_audio(unquote(path[len("/api/audio/"):]))
                return
            if path.startswith("/exports/"):
                name = unquote(path[len("/exports/"):])
                if not EXPORT_RE.match(name):
                    self._send_json(404, {"error": "Not found"})
                    return
                file_path = ctx.exports_dir / name
                if not file_path.is_file():
                    self._send_json(404, {"error": "Not found"})
                    return
                content_type = (
                    "text/csv; charset=utf-8"
                    if name.endswith(".csv")
                    else "text/html; charset=utf-8"
                )
                self._serve_file(
                    file_path,
                    content_type,
                    {"Content-Disposition": f'attachment; filename="{name}"'},
                )
                return
            self._send_json(404, {"error": "Not found"})

        def _serve_audio(self, clip_id: str):
            clips = list_clips(ctx.clips_dir)
            if not any(clip["id"] == clip_id for clip in clips):
                self._send_json(404, {"error": "Not found"})
                return
            file_path = ctx.clips_dir / clip_id
            try:
                size = file_path.stat().st_size
            except OSError:
                self._send_json(404, {"error": "Not found"})
                return
            mime = AUDIO_MIME.get(file_path.suffix.lower(), "application/octet-stream")
            range_header = self.headers.get("Range")
            start, end, status = 0, size - 1, 200
            if range_header:
                match = re.match(r"^bytes=(\d+)-(\d*)$", range_header.strip())
                if not match:
                    self._send_bytes(
                        416,
                        b"",
                        mime,
                        {"Accept-Ranges": "bytes", "Content-Range": f"bytes */{size}"},
                    )
                    return
                start = int(match.group(1))
                if match.group(2):
                    end = min(int(match.group(2)), size - 1)
                if start >= size or end < start:
                    self._send_bytes(
                        416,
                        b"",
                        mime,
                        {"Accept-Ranges": "bytes", "Content-Range": f"bytes */{size}"},
                    )
                    return
                status = 206
            length = max(0, end - start + 1)
            extra = {"Accept-Ranges": "bytes"}
            if status == 206:
                extra["Content-Range"] = f"bytes {start}-{end}/{size}"
            try:
                self.send_response(status)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(length))
                self.send_header("Cache-Control", "no-store")
                for key, value in extra.items():
                    self.send_header(key, value)
                self.end_headers()
                if self.command == "HEAD":
                    return
                remaining = length
                with open(file_path, "rb") as handle:
                    handle.seek(start)
                    while remaining > 0:
                        chunk = handle.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass

    return Handler


class RaterHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def create_server(ctx: RaterContext, port: int = 8765) -> RaterHTTPServer:
    handler = make_handler(ctx)
    try:
        return RaterHTTPServer(("127.0.0.1", port), handler)
    except OSError as exc:
        in_use = getattr(exc, "winerror", None) == 10048 or "10048" in str(exc)
        if not in_use and getattr(exc, "errno", None) in (98, 48):
            in_use = True
        if in_use:
            raise SystemExit(f"Port {port} is in use. Try --port {port + 1}.") from exc
        raise


def serve(ctx: RaterContext, port: int = 8765, open_browser: bool = True) -> None:
    httpd = create_server(ctx, port)
    actual_port = httpd.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"Tagalog Clip Rater running at {url}", flush=True)
    print(f"Clips folder: {ctx.clips_dir}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
    finally:
        httpd.server_close()
