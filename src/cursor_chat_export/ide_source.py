"""Read Cursor IDE composer chats from ``state.vscdb``.

``state.vscdb`` is a SQLite file (typically a few hundred MB up to a
few GB). We open it read-only and never modify it.

Relevant tables / keys:

* ``ItemTable``
    * ``composer.composerHeaders``: a JSON blob listing every chat's
      metadata (id, title, timestamps, workspace). This is the "chat
      list" index.

* ``cursorDiskKV``
    * ``bubbleId:<composerId>:<bubbleId>``: the full JSON of one bubble
      (a single user message or assistant reply).

Everything else in the DB is ignored.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Callable

from .render import (
    DEFAULT_MAX_TEXT,
    DEFAULT_MAX_TOOL_RESULT,
    render_bubble,
    short,
)
from .slug import slugify, workspace_slug


def _decode(v):
    if isinstance(v, bytes):
        try:
            return v.decode("utf-8")
        except UnicodeDecodeError:
            return v.decode("utf-8", errors="replace")
    return v


def _ts_str(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""


def _ts_date(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d")
    except Exception:
        return "0000-00-00"


def export_ide(
    db_path: Path,
    out_dir: Path,
    *,
    max_text: int = DEFAULT_MAX_TEXT,
    max_tool_result: int = DEFAULT_MAX_TOOL_RESULT,
    log: Callable[[str], None] = print,
) -> list[dict]:
    """Read ``state.vscdb`` and write one Markdown file per chat.

    Files land at ``<out_dir>/<project_slug>/ide_*.md``.

    Returns a list of entry dicts (one per non-empty chat) for the INDEX.
    """
    if not db_path.exists():
        log(f"[ide] not found: {db_path}, skip")
        return []

    log(f"[ide] open ro: {db_path}")
    # Read-only URI lets us open the DB even while Cursor is running
    # (WAL mode allows concurrent readers).
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.text_factory = bytes

    try:
        row = conn.execute(
            "SELECT value FROM ItemTable WHERE key='composer.composerHeaders'"
        ).fetchone()
        if not row:
            log("[ide] composer.composerHeaders missing, skip")
            return []
        headers = json.loads(_decode(row[0]))
        composers: list[dict] = headers.get("allComposers", [])
        log(f"[ide] composerHeaders: {len(composers)} chats")

        # Pull every bubble into memory once and bucket by composerId.
        # 47k bubbles is a few hundred MB of JSON; one table scan plus
        # one sort per chat beats scanning the table per chat.
        log("[ide] loading bubbles ...")
        buckets: dict[str, list[tuple[str, dict]]] = {}
        n_bubble = 0
        for k, v in conn.execute(
            "SELECT key, value FROM cursorDiskKV WHERE key LIKE 'bubbleId:%'"
        ):
            k = _decode(k)
            v = _decode(v)
            if not v:
                continue
            try:
                b = json.loads(v)
            except Exception:
                continue
            parts = k.split(":")
            if len(parts) < 3:
                continue
            cid, bid = parts[1], parts[2]
            buckets.setdefault(cid, []).append((bid, b))
            n_bubble += 1
        log(f"[ide] bubbles={n_bubble}, composers_with_bubbles={len(buckets)}")

        entries: list[dict] = []
        for c in composers:
            cid = c.get("composerId")
            if not cid:
                continue
            bubbles = buckets.get(cid, [])

            def _bk(x: tuple[str, dict]) -> tuple[int, str]:
                ts = x[1].get("createdAt") or 0
                try:
                    ts = int(ts)
                except Exception:
                    ts = 0
                return (ts, str(x[0]))

            bubbles.sort(key=_bk)

            title = c.get("name") or c.get("subtitle") or "untitled"
            created = c.get("createdAt") or 0
            updated = c.get("lastUpdatedAt") or created
            wsp = c.get("workspaceIdentifier", {})
            wsp_path = ""
            if isinstance(wsp, dict):
                cp = wsp.get("configPath") or {}
                wsp_path = (cp.get("path") if isinstance(cp, dict) else "") or ""
            proj = workspace_slug(wsp_path)

            lines: list[str] = [
                f"# {title}",
                "",
                f"- id: {cid}",
                "- kind: ide",
                f"- created: {_ts_str(created)}",
                f"- updated: {_ts_str(updated)}",
            ]
            if wsp_path:
                lines.append(f"- workspace: {wsp_path}")
            if c.get("subtitle") and c.get("subtitle") != title:
                lines.append(f"- subtitle: {short(c['subtitle'], 200)}")
            lines.append(
                f"- mode: {c.get('unifiedMode') or c.get('forceMode') or ''}"
            )
            if c.get("isArchived"):
                lines.append("- archived: true")

            msg_count = 0
            for _bid, b in bubbles:
                blk = render_bubble(
                    b, max_text=max_text, max_tool_result=max_tool_result
                )
                if blk:
                    lines.append("")
                    lines.append(blk)
                    msg_count += 1
            if msg_count == 0:
                # All bubbles were empty — skip, don't emit a hollow md.
                continue

            lines.append("")
            md = "\n".join(lines)

            date = _ts_date(created or updated)
            slug = slugify(title)
            proj_dir = out_dir / proj
            proj_dir.mkdir(parents=True, exist_ok=True)
            fname = f"ide_{date}_{slug}_{cid[:8]}.md"
            (proj_dir / fname).write_text(md, encoding="utf-8")

            entries.append(
                {
                    "kind": "ide",
                    "project": proj,
                    "path": f"{proj}/{fname}",
                    "id": cid,
                    "title": title,
                    "created": created,
                    "updated": updated,
                    "messages": msg_count,
                    "workspace": wsp_path,
                }
            )

        log(f"[ide] wrote {len(entries)} md")
        return entries
    finally:
        conn.close()
