"""CLI launcher for oniro."""

from __future__ import annotations

import argparse
import os


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oniro", description="Local-first AI dream journal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default=None, help="Path to SQLite database")
    parser.add_argument("--demo", action="store_true", help="Run in local demo mode without an external LLM")
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)

    if args.db:
        os.environ["ONIRO_DB"] = args.db
    if args.demo:
        os.environ["ONIRO_DEMO"] = "1"

    import uvicorn

    uvicorn.run("src.main:app", host=args.host, port=args.port, reload=args.reload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
