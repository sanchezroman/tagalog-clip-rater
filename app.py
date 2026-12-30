"""Tagalog Clip Rater — local entry point.

Usage: python app.py [--clips DIR] [--port 8765] [--no-browser]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from rater.server import RaterContext, serve

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        prog="app.py",
        description="Tagalog Clip Rater — local, offline speech clip rating app.",
    )
    parser.add_argument(
        "--clips",
        default=str(ROOT / "clips"),
        help="folder containing .wav/.mp3/.m4a clips (default: ./clips)",
    )
    parser.add_argument("--port", type=int, default=8765, help="local port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)

    clips_dir = Path(args.clips)
    if not clips_dir.is_absolute():
        clips_dir = (Path.cwd() / clips_dir).resolve()
    ctx = RaterContext.create(ROOT, clips_dir)
    serve(ctx, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
