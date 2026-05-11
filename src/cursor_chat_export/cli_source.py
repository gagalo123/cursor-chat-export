"""Read Cursor Agent CLI transcripts from ``~/.cursor/projects``.

Layout on disk::

    ~/.cursor/projects/
        <project_slug>/
            agent-transcripts/
                <session_uuid>/
                    <session_uuid>.jsonl

Each ``.jsonl`` is one CLI session. Lines are
``{"role": "...", "message": {"content": [...]}}`` records.

We pick a human-readable title from the first non-noisy user message and
write one Markdown file per session.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .render import DEFAULT_MAX_TEXT, clean_user, short, truncate
from .slug import normalize_proj, slugify

# Lines that are pure XML-ish tags (no human content) — skip as title.
_TAG_LINE = re.compile(r"^\s*</?\w[\w-]*[^>]*/?>\s*$")

# Lowercased prefixes of lines that are auto-injected context — also
# not useful as a chat title.
_TITLE_NOISE_PREFIX: tuple[str, ...] = (
    "<timestamp",
    "<environment",
    "<system",
    "<open_",
    "<user_info",
    "<agent_",
    "[attached",
    "[git_diff",
    "[open_and_",
    "[system_",
    "[environment",
    "[user_info",
)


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


def export_cli(
    projects_root: Path,
    out_dir: Path,
    *,
    max_text: int = DEFAULT_MAX_TEXT,
    log: Callable[[str], None] = print,
) -> list[dict]:
    """Walk ``projects_root`` and emit one Markdown file per CLI session.

    Files land at ``<out_dir>/<project_slug>/cli_*.md``. Project slugs
    are normalized via :func:`.slug.normalize_proj` so IDE and CLI
    archives of the same workspace merge into one folder.
    """
    if not projects_root.exists():
        log(f"[cli] not found: {projects_root}, skip")
        return []

    entries: list[dict] = []
    for proj_dir in sorted(projects_root.iterdir()):
        at = proj_dir / "agent-transcripts"
        if not at.is_dir():
            continue
        proj_name = normalize_proj(proj_dir.name)
        proj_out = out_dir / proj_name
        proj_out.mkdir(parents=True, exist_ok=True)
        for sub in sorted(at.iterdir()):
            if not sub.is_dir():
                continue
            jsonl = sub / f"{sub.name}.jsonl"
            if not jsonl.exists():
                # Fallback: pick any .jsonl in the session folder.
                cands = list(sub.glob("*.jsonl"))
                if not cands:
                    continue
                jsonl = cands[0]
            try:
                e = _render_jsonl(jsonl, proj_out, proj_name, max_text=max_text)
                if e:
                    entries.append(e)
            except Exception as ex:
                log(f"[cli] skip {jsonl}: {ex}")
    log(f"[cli] wrote {len(entries)} md")
    return entries


def _render_jsonl(
    jsonl: Path,
    out_dir: Path,
    proj_name: str,
    *,
    max_text: int,
) -> dict | None:
    msgs: list[dict] = []
    with jsonl.open() as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                msgs.append(json.loads(line))
            except Exception:
                # Skip malformed lines silently — the file as a whole
                # can still be useful.
                pass
    if not msgs:
        return None

    sid = jsonl.stem
    title = _pick_title(msgs) or "untitled"
    mtime_ms = int(jsonl.stat().st_mtime * 1000)

    lines: list[str] = [
        f"# {title}",
        "",
        f"- id: {sid}",
        "- kind: cli",
        f"- project: {proj_name}",
        f"- file_mtime: {_ts_str(mtime_ms)}",
        f"- turns: {len(msgs)}",
    ]

    msg_count = 0
    for m in msgs:
        role = m.get("role")
        if role not in ("user", "assistant"):
            continue
        c = m.get("message", {}).get("content")
        if not isinstance(c, list):
            continue
        chunks: list[str] = []
        for it in c:
            if not isinstance(it, dict):
                continue
            t = it.get("type")
            if t == "text":
                tx = (it.get("text") or "").strip()
                if not tx:
                    continue
                if role == "user":
                    tx = clean_user(tx)
                chunks.append(truncate(tx, max_text))
            elif t == "tool_use":
                name = it.get("name") or "tool"
                inp = it.get("input") or {}
                inp_s = (
                    json.dumps(inp, ensure_ascii=False)
                    if not isinstance(inp, str)
                    else inp
                )
                chunks.append(f"[tool {name} args={short(inp_s, 200)}]")
        if not chunks:
            continue
        tag = "U" if role == "user" else "A"
        lines.append("")
        lines.append(f"## {tag}")
        lines.append("\n\n".join(chunks))
        msg_count += 1

    lines.append("")
    md = "\n".join(lines)

    date = _ts_date(mtime_ms)
    fname = f"cli_{date}_{slugify(title, 30)}_{sid[:8]}.md"
    (out_dir / fname).write_text(md, encoding="utf-8")

    return {
        "kind": "cli",
        "project": proj_name,
        "path": f"{proj_name}/{fname}",
        "id": sid,
        "title": title,
        "created": mtime_ms,
        "updated": mtime_ms,
        "messages": msg_count,
        "workspace": proj_name,
    }


def _pick_title(msgs: list[dict]) -> str:
    """First non-noisy line of the first user message, capped to 80 chars."""
    for m in msgs:
        if m.get("role") != "user":
            continue
        c = m.get("message", {}).get("content")
        if not isinstance(c, list):
            continue
        for it in c:
            if not isinstance(it, dict) or it.get("type") != "text":
                continue
            tx = clean_user(it.get("text") or "").strip()
            for ln in tx.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                if _TAG_LINE.match(ln):
                    continue
                low = ln.lower()
                if any(low.startswith(p) for p in _TITLE_NOISE_PREFIX):
                    continue
                return ln[:80]
    return ""
