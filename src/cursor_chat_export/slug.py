"""Slug helpers for filesystem-safe titles and project directory names."""

from __future__ import annotations

import re

# Allow CJK + ASCII word chars + hyphen; everything else becomes "-".
_SAFE = re.compile(r"[^\w\u4e00-\u9fff\-]+")


def slugify(s: str, n: int = 40) -> str:
    """Turn an arbitrary string into a short, filesystem-safe slug.

    Only the first line is used; the result is truncated to ``n`` chars.
    Falls back to ``"untitled"`` if nothing survives.
    """
    s = (s or "").strip().splitlines()[0] if s else ""
    s = _SAFE.sub("-", s).strip("-")
    return s[:n] or "untitled"


def normalize_proj(s: str) -> str:
    """Normalize a project directory name.

    Cursor's own naming for ``~/.cursor/projects/<slug>/`` is inconsistent:

    * ``foo.code-workspace`` sometimes becomes ``foo-code-workspace``.
    * ``bar/workspace.json`` sometimes becomes ``bar-workspace-json``.

    As a result the *same* workspace can end up in two folders (one from
    the IDE side, one from the CLI side). This function strips those
    trailing suffixes and collapses repeated ``-`` so both sides agree.
    """
    s = s.strip().strip("-")
    for suf in ("-code-workspace", "-workspace-json", "-code"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "_no_workspace"


def workspace_slug(path: str) -> str:
    """Absolute workspace path -> project directory name.

    Matches the convention used by ``~/.cursor/projects``. Example::

        /home/alice/work/design pattern.code-workspace
          -> home-alice-work-design-pattern

        /home/alice/work/video-pipeline/cyber-video-pipeline.code-workspace
          -> home-alice-work-video-pipeline-cyber-video-pipeline
    """
    if not path:
        return "_no_workspace"
    s = path.strip().lstrip("/")
    for suf in (".code-workspace",):
        if s.endswith(suf):
            s = s[: -len(suf)]
    s = re.sub(r"[/\s]+", "-", s)
    s = _SAFE.sub("-", s).strip("-")
    return normalize_proj(s) or "_no_workspace"
