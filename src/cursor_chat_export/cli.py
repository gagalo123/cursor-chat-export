"""``cursor-chat-export`` CLI entry point.

Run ``cursor-chat-export --help`` for usage.

Designed for periodic execution (cron / systemd timer):

* Idempotent — re-runs just overwrite the same files.
* Optional ``--lock FILE`` prevents overlapping runs (stale-lock aware).
* ``--json`` emits a structured summary for downstream tooling.
* Non-zero exit code only on real errors; a lock conflict exits ``0``.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from . import __version__
from .config import from_args
from .exporter import run_source


def _setup_log(level: str) -> None:
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        datefmt="%H:%M:%S",
    )


class _LockBusy(Exception):
    """Raised when a live lock file is already in place."""


def _try_lock(path: Path) -> None:
    """Best-effort PID lockfile. Stale locks (dead PID) are reclaimed."""
    if path.exists():
        try:
            pid = int(path.read_text().strip())
        except (ValueError, FileNotFoundError):
            pid = 0
        if pid > 0:
            try:
                os.kill(pid, 0)
                raise _LockBusy(f"another instance is running (pid={pid})")
            except ProcessLookupError:
                pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(os.getpid()))


def _unlock(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cursor-chat-export",
        description=(
            "Export Cursor IDE composer chats and Agent CLI transcripts "
            "into AI-friendly Markdown (token-efficient, grouped by "
            "project)."
        ),
    )
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument(
        "--db",
        help=(
            "path to Cursor's state.vscdb "
            "(default: $HOME/.config/Cursor/User/globalStorage/state.vscdb)"
        ),
    )
    p.add_argument(
        "--projects",
        help=(
            "path to Cursor's per-project dir "
            "(default: $HOME/.cursor/projects)"
        ),
    )
    p.add_argument(
        "--home",
        help=(
            "treat this directory as $HOME for autodetection, e.g. "
            "/home/alice. Implies a single source."
        ),
    )
    p.add_argument(
        "--out",
        help="output directory (default: ./cursor_export)",
    )
    p.add_argument("--name", help="source name (shown in INDEX header)")
    p.add_argument(
        "--config",
        help="TOML file describing one or more sources (see examples/)",
    )
    p.add_argument(
        "--max-text",
        type=int,
        default=0,
        help="max chars per text block before middle-truncating (default 6000)",
    )
    p.add_argument(
        "--max-tool-result",
        type=int,
        default=0,
        help="max chars kept from a tool result preview (default 300)",
    )
    p.add_argument(
        "--lock",
        default="",
        help="optional PID lockfile to prevent overlapping runs",
    )
    p.add_argument(
        "--log-level",
        default="info",
        choices=["debug", "info", "warning", "error"],
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="emit a JSON summary to stdout (handy for cron/monitoring)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    _setup_log(args.log_level)
    log = logging.getLogger("cursor-chat-export")

    lockfile = Path(args.lock).expanduser() if args.lock else None
    if lockfile is not None:
        try:
            _try_lock(lockfile)
        except _LockBusy as e:
            log.warning(str(e))
            return 0

    try:
        sources = from_args(args)
        if not sources:
            log.error("no sources resolved; nothing to do")
            return 2

        t0 = time.time()
        results = [run_source(s, log=log.info) for s in sources]
        elapsed = time.time() - t0

        summary = {"sources": results, "elapsed_sec": round(elapsed, 2)}
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            log.info(f"DONE in {elapsed:.1f}s")
            for r in results:
                log.info(
                    f"  [{r['name'] or '_'}] ide={r['ide']} cli={r['cli']} "
                    f"total={r['total']} out={r['out']}"
                )
        return 0
    except Exception as e:
        log.error(f"FAIL: {e}")
        if args.log_level == "debug":
            import traceback

            traceback.print_exc()
        return 1
    finally:
        if lockfile is not None:
            _unlock(lockfile)


if __name__ == "__main__":
    sys.exit(main())
