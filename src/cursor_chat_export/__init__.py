"""Cursor chat export.

Extract Cursor IDE composer chats (from ``state.vscdb``) and Agent CLI
transcripts (``*.jsonl``) into token-friendly Markdown grouped by project,
so the archive stays cheap to re-read with an LLM.
"""

__version__ = "0.1.0"
