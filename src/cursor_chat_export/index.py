"""Generate ``INDEX.md`` — a single file the AI grep/reads first.

The index has two parts:

1. *Project list*: a project x (sessions / ide / cli) table, sorted by
   total session count. Helpful to see which workspace is the noisiest.
2. *Sessions per project*: a sub-table per project, sorted newest-first.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path


def _cell(s) -> str:
    if not isinstance(s, str):
        s = str(s)
    return s.replace("|", "\\|").replace("\n", " ")[:120]


def _ts_str(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""


def write_index(
    entries: list[dict],
    out_dir: Path,
    *,
    source_name: str = "",
) -> Path:
    """Write ``out_dir/INDEX.md`` and return its path."""
    proj_counter: Counter[str] = Counter()
    for e in entries:
        proj_counter[e.get("project") or "_no_workspace"] += 1

    head = "# Cursor chat archive"
    if source_name:
        head += f" — {source_name}"

    lines: list[str] = [head, ""]
    lines.append(f"- sessions: {len(entries)}")
    lines.append(
        f"- ide: {sum(1 for e in entries if e['kind'] == 'ide')}, "
        f"cli: {sum(1 for e in entries if e['kind'] == 'cli')}"
    )
    lines.append(f"- projects: {len(proj_counter)}")
    lines.append(f"- generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append("")
    lines.append(
        "Tip: grep this file first; then open one or two `.md` files in the "
        "matching project folder."
    )
    lines.append("")

    lines.append("## Part 1: projects (most sessions first)")
    lines.append("")
    lines.append("| project | sessions | ide | cli |")
    lines.append("|---|---|---|---|")
    proj_stats: dict[str, dict[str, int]] = {}
    for e in entries:
        p = e.get("project") or "_no_workspace"
        s = proj_stats.setdefault(p, {"ide": 0, "cli": 0})
        s[e["kind"]] += 1
    for p, _ in proj_counter.most_common():
        s = proj_stats[p]
        lines.append(
            f"| `{p}` | {s['ide'] + s['cli']} | {s['ide']} | {s['cli']} |"
        )
    lines.append("")

    lines.append("## Part 2: sessions (grouped by project, newest first)")
    lines.append("")
    entries_by_proj: dict[str, list[dict]] = {}
    for e in entries:
        entries_by_proj.setdefault(e.get("project") or "_no_workspace", []).append(e)
    for p, _ in proj_counter.most_common():
        es = sorted(
            entries_by_proj[p],
            key=lambda x: x.get("updated") or x.get("created") or 0,
            reverse=True,
        )
        lines.append(f"### {p}  ({len(es)} sessions)")
        lines.append("")
        lines.append("| date | kind | title | msgs | path |")
        lines.append("|---|---|---|---|---|")
        for e in es:
            d = _ts_str(e.get("updated") or e.get("created"))
            lines.append(
                f"| {d} | {e['kind']} | {_cell(e['title'])} | {e['messages']} "
                f"| `{e['path']}` |"
            )
        lines.append("")

    p = out_dir / "INDEX.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p
