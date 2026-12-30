import math
import shutil
import tempfile
import threading
import wave
from pathlib import Path

from rater.server import RaterContext, create_server

ROOT = Path(__file__).resolve().parents[1]


def make_wav(path: Path, seconds: float = 1.0, freq: float = 440.0, rate: int = 8000) -> None:
    count = int(seconds * rate)
    frames = bytearray()
    for i in range(count):
        sample = int(12000 * math.sin(2 * math.pi * freq * i / rate))
        frames += int(sample).to_bytes(2, "little", signed=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(frames))


def _prepare_root(clip_names) -> tuple[tempfile.TemporaryDirectory, Path]:
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    for sub in ("clips", "data", "exports", "web"):
        (root / sub).mkdir()
    shutil.copy(ROOT / "rubric.example.json", root / "rubric.example.json")
    shutil.copy(ROOT / "rubric.example.json", root / "rubric.json")
    for name in ("index.html", "style.css", "app.mjs", "core.mjs"):
        src = ROOT / "web" / name
        if src.exists():
            shutil.copy(src, root / "web" / name)
    clips_dir = root / "clips"
    for name in clip_names:
        path = clips_dir / name
        if path.suffix.lower() == ".wav":
            make_wav(path)
        else:
            path.write_bytes(b"not really audio: " + name.encode("utf-8"))
    return tmp, root


def make_ctx(clip_names=()):
    tmp, root = _prepare_root(clip_names)
    ctx = RaterContext.create(root)
    return tmp, root, ctx


def make_env(clip_names=()):
    tmp, root = _prepare_root(clip_names)
    ctx = RaterContext.create(root)
    server = create_server(ctx, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def stop():
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        tmp.cleanup()

    return {
        "base": base,
        "base_url": base,
        "root": root,
        "clips_dir": root / "clips",
        "data_dir": root / "data",
        "exports_dir": root / "exports",
        "server": server,
        "ctx": ctx,
        "stop": stop,
    }
