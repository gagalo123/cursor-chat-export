"""Render Cursor bubbles / tool calls into token-friendly Markdown.

Token-saving strategy (aligned with the goal of "an AI re-reads this later"):

* Trim message bodies longer than ``max_text`` chars (keep head + tail).
* Tool results are kept only as a short preview (``max_tool_result``).
* User messages have all auto-injected context blocks stripped:
  ``<attached_files>``, ``<system_*>``, ``<environment_*>``,
  ``<open_and_recently_viewed_files>``, etc. We leave a tiny
  ``[xxx omitted]`` placeholder so the signal "this was here" survives
  without burning tokens on the payload.
* Empty bubbles (Cursor writes a lot of metadata-only bubbles with no
  text) are dropped entirely.
"""

from __future__ import annotations

import json
import re

# ---------------- Defaults (overridable from CLI / config) ----------------

DEFAULT_MAX_TEXT: int = 6000
DEFAULT_MAX_TOOL_RESULT: int = 300
DEFAULT_MAX_ATTACHED_FALLBACK: int = 200
DEFAULT_MAX_THINKING: int = 300

# ---------------- Regexes ----------------

ATTACHED_RE = re.compile(r"<attached_files>(.*?)</attached_files>", re.DOTALL)
CODE_SEL_RE = re.compile(
    r'<code_selection\s+path="([^"]+)"(?:\s+lines="([^"]+)")?\s*>.*?</code_selection>',
    re.DOTALL,
)
FILE_TAG_RE = re.compile(
    r'<(file|attached_file)\s+path="([^"]+)"(?:\s+lines="([^"]+)")?\s*>.*?</\1>',
    re.DOTALL,
)

# Context blocks Cursor auto-injects that are noise to re-read later.
# They were ephemeral context for the live agent; in an archive we just
# replace them with "[xxx omitted]" — keeps the signal, drops the cost.
NOISE_BLOCK_TAGS: tuple[str, ...] = (
    "open_and_recently_viewed_files",
    "git_diff_from_branch_to_main",
    "system_reminder",
    "system_notification",
    "environment_info",
    "agent_transcripts",
    "user_info",
    "available_skills",
    "agent_skills",
    "open_files",
    "terminal_files_information",
    "code_changes_review",
    "previously_edited_files",
    "linter_errors",
)


# ---------------- String truncation ----------------


def short(s, n: int = 300) -> str:
    """Tail-truncate a string with a ``... [+N]`` marker."""
    if not isinstance(s, str):
        s = str(s)
    if len(s) <= n:
        return s
    return s[:n] + f"... [+{len(s) - n}]"


def truncate(s, n: int = DEFAULT_MAX_TEXT) -> str:
    """Middle-truncate a long body, keeping head and tail."""
    if not isinstance(s, str):
        s = str(s)
    if len(s) <= n:
        return s
    keep = n // 2 - 50
    return f"{s[:keep]}\n\n... [omitted {len(s) - 2 * keep} chars] ...\n\n{s[-keep:]}"


# ---------------- User message cleaning ----------------


def strip_attached(text: str) -> str:
    """Replace ``<attached_files>...</attached_files>`` blocks with refs.

    Cursor frequently embeds hundreds of lines of file content inside
    ``<attached_files>`` as live context. Re-reading that later is pure
    waste — we already know the file path and line range.
    """

    def repl(m: re.Match) -> str:
        inner = m.group(1)
        refs: list[str] = []
        for cm in CODE_SEL_RE.finditer(inner):
            p, ln = cm.group(1), cm.group(2)
            refs.append(f"@{p}" + (f":{ln}" if ln else ""))
        for cm in FILE_TAG_RE.finditer(inner):
            p, ln = cm.group(2), cm.group(3)
            refs.append(f"@{p}" + (f":{ln}" if ln else ""))
        if not refs:
            stripped = re.sub(r"\s+", " ", inner).strip()
            return f"[attached: {short(stripped, DEFAULT_MAX_ATTACHED_FALLBACK)}]"
        return "[attached] " + " ".join(refs)

    return ATTACHED_RE.sub(repl, text)


def _strip_noise_blocks(text: str) -> str:
    for tag in NOISE_BLOCK_TAGS:
        text = re.sub(
            rf"<{tag}[^>]*>.*?</{tag}>",
            f"[{tag} omitted]",
            text,
            flags=re.DOTALL,
        )
    # <user_query>...</user_query> wraps the actual prompt; unwrap it.
    text = re.sub(r"<user_query[^>]*>\s*", "", text, flags=re.DOTALL)
    text = re.sub(r"\s*</user_query>", "", text, flags=re.DOTALL)
    # <timestamp>...</timestamp> is pure noise, drop the whole line.
    text = re.sub(r"<timestamp[^>]*>.*?</timestamp>\n?", "", text, flags=re.DOTALL)
    return text


def clean_user(text: str) -> str:
    """Run all the user-message cleaners (strip attached + noise blocks)."""
    return _strip_noise_blocks(strip_attached(text))


# ---------------- Tool calls ----------------


def render_tool(tfd: dict, max_result: int = DEFAULT_MAX_TOOL_RESULT) -> str:
    """Render ``toolFormerData`` into ``[tool NAME args=...]\\n→ <result>``.

    We keep only the tool name, args summary, and a short result preview.
    Binary blobs (``toolCallBinary``) and intermediate state fields are
    dropped.
    """
    name = tfd.get("name") or tfd.get("tool") or "tool"
    args = tfd.get("rawArgs") or tfd.get("params") or ""
    if isinstance(args, str):
        try:
            args_obj = json.loads(args)
        except Exception:
            args_obj = args
    else:
        args_obj = args
    args_s = (
        json.dumps(args_obj, ensure_ascii=False)
        if not isinstance(args_obj, str)
        else args_obj
    )
    args_s = short(args_s, 200)

    result = tfd.get("result")
    if isinstance(result, str):
        try:
            result_obj = json.loads(result)
        except Exception:
            result_obj = result
    else:
        result_obj = result

    res_s = ""
    if isinstance(result_obj, dict):
        for k in ("contents", "output", "stdout", "text", "result"):
            v = result_obj.get(k)
            if isinstance(v, str) and v:
                res_s = v
                break
        if not res_s:
            res_s = json.dumps(result_obj, ensure_ascii=False)
    elif isinstance(result_obj, str):
        res_s = result_obj

    line = f"[tool {name} args={args_s}]"
    if res_s:
        line += f"\n→ {short(res_s, max_result)}"
    return line


# ---------------- IDE bubble ----------------


def render_bubble(
    b: dict,
    *,
    max_text: int = DEFAULT_MAX_TEXT,
    max_tool_result: int = DEFAULT_MAX_TOOL_RESULT,
) -> str:
    """Render one IDE bubble into a Markdown block. Empty bubbles -> ``""``.

    Bubble ``type``: ``1`` = user, ``2`` = assistant.
    """
    t = b.get("type")
    if t == 1:
        role = "U"
    elif t == 2:
        role = "A"
    else:
        role = f"?{t}"
    text = (b.get("text") or "").strip()

    parts: list[str] = []
    if t == 1 and text:
        parts.append(clean_user(text))
    elif t == 2:
        for tb in b.get("allThinkingBlocks") or []:
            if isinstance(tb, dict):
                tx = tb.get("text") or tb.get("redactedText") or ""
                if tx:
                    parts.append(
                        f"<thinking> {short(tx, DEFAULT_MAX_THINKING)} </thinking>"
                    )
        if text:
            parts.append(text)
        tfd = b.get("toolFormerData")
        if isinstance(tfd, dict):
            parts.append(render_tool(tfd, max_tool_result))

    if not parts:
        return ""

    body = "\n\n".join(p for p in parts if p)
    body = truncate(body, max_text)
    return f"## {role}\n{body}"
