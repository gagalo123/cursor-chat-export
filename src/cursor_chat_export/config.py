"""Build ``Source`` instances from CLI args / env / TOML file / autodetect.

Precedence (highest first):

1. ``--config FILE``: load one or more sources from a TOML file.
2. ``--db / --projects / --out / --home / --name``: single source from
   the CLI.
3. Environment variables: ``CURSOR_EXPORT_DB``,
   ``CURSOR_EXPORT_PROJECTS``, ``CURSOR_EXPORT_OUT``,
   ``CURSOR_EXPORT_HOME``.
4. Autodetect: assume the current ``$HOME``.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .exporter import Source


def _toml_load(path: Path) -> dict:
    if sys.version_info >= (3, 11):
        import tomllib

        with open(path, "rb") as f:
            return tomllib.load(f)
    raise RuntimeError("TOML config requires Python 3.11+")


def autodetect(home: Path | None = None) -> Source:
    """Build a Source from ``$HOME`` (or the override)."""
    home = home or Path.home()
    return Source(
        name=home.name,
        db=home / ".config" / "Cursor" / "User" / "globalStorage" / "state.vscdb",
        projects=home / ".cursor" / "projects",
    )


def from_args(args) -> list[Source]:
    """Resolve the final list of ``Source`` objects from CLI args."""
    if getattr(args, "config", None):
        return _from_config(Path(args.config).expanduser())

    home_str = args.home or os.environ.get("CURSOR_EXPORT_HOME")
    home = Path(home_str).expanduser() if home_str else None
    src = autodetect(home) if home else autodetect()

    db = args.db or os.environ.get("CURSOR_EXPORT_DB")
    if db:
        src.db = Path(db).expanduser()
    projects = args.projects or os.environ.get("CURSOR_EXPORT_PROJECTS")
    if projects:
        src.projects = Path(projects).expanduser()
    out = args.out or os.environ.get("CURSOR_EXPORT_OUT") or "./cursor_export"
    src.out = Path(out).expanduser()
    if args.name:
        src.name = args.name
    if args.max_text:
        src.max_text = args.max_text
    if args.max_tool_result:
        src.max_tool_result = args.max_tool_result
    return [src]


def _from_config(path: Path) -> list[Source]:
    """Load a multi-source TOML config (see ``examples/config.example.toml``)."""
    data = _toml_load(path)
    defaults = data.get("defaults", {}) or {}
    default_out = defaults.get("out", "./cursor_export")

    sources: list[Source] = []
    for s in data.get("sources", []) or []:
        name = s.get("name", "")
        # Per-source ``out`` overrides defaults; otherwise concatenate
        # default_out with the source name so they don't clobber.
        if "out" in s:
            out = Path(os.path.expanduser(s["out"]))
        else:
            out = Path(os.path.expanduser(default_out))
            if name:
                out = out / name

        sources.append(
            Source(
                name=name,
                db=Path(os.path.expanduser(s["db"])) if s.get("db") else None,
                projects=(
                    Path(os.path.expanduser(s["projects"]))
                    if s.get("projects")
                    else None
                ),
                out=out,
                max_text=int(
                    s.get("max_text", defaults.get("max_text", 6000))
                ),
                max_tool_result=int(
                    s.get(
                        "max_tool_result",
                        defaults.get("max_tool_result", 300),
                    )
                ),
            )
        )
    return sources
