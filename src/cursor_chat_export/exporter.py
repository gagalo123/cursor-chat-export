"""High-level orchestration: run one ``Source`` to completion."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .cli_source import export_cli
from .ide_source import export_ide
from .index import write_index
from .render import DEFAULT_MAX_TEXT, DEFAULT_MAX_TOOL_RESULT


@dataclass
class Source:
    """One Cursor installation to export.

    Attributes:
        name: Human-readable label (used in the INDEX header).
        db: Path to ``state.vscdb``; ``None`` skips the IDE side.
        projects: Path to ``~/.cursor/projects``; ``None`` skips CLI.
        out: Output directory; will be created if it does not exist.
        max_text: Max chars per text block before middle-truncating.
        max_tool_result: Max chars kept from a tool's result preview.
    """

    name: str = ""
    db: Path | None = None
    projects: Path | None = None
    out: Path = field(default_factory=lambda: Path("cursor_export"))
    max_text: int = DEFAULT_MAX_TEXT
    max_tool_result: int = DEFAULT_MAX_TOOL_RESULT


def run_source(src: Source, *, log: Callable[[str], None] = print) -> dict:
    """Run the full export for one source. Returns a summary dict."""
    src.out.mkdir(parents=True, exist_ok=True)
    log(f"=== source: {src.name or '(unnamed)'} ===")
    log(f"  db:       {src.db}")
    log(f"  projects: {src.projects}")
    log(f"  out:      {src.out}")

    ide_entries: list[dict] = []
    cli_entries: list[dict] = []
    if src.db is not None:
        ide_entries = export_ide(
            src.db,
            src.out,
            max_text=src.max_text,
            max_tool_result=src.max_tool_result,
            log=log,
        )
    if src.projects is not None:
        cli_entries = export_cli(
            src.projects,
            src.out,
            max_text=src.max_text,
            log=log,
        )
    all_entries = ide_entries + cli_entries
    idx = write_index(all_entries, src.out, source_name=src.name)
    log(f"  index:    {idx}")
    return {
        "name": src.name,
        "out": str(src.out),
        "ide": len(ide_entries),
        "cli": len(cli_entries),
        "total": len(all_entries),
        "index": str(idx),
    }
