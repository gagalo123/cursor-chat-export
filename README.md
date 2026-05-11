# cursor-chat-export

Export Cursor chat history into AI-friendly Markdown, grouped by project.

Cursor stores two parallel chat logs on disk:

- **IDE composer chats** — embedded inside a SQLite database at
  `~/.config/Cursor/User/globalStorage/state.vscdb` (often several GB).
- **Agent CLI transcripts** — `*.jsonl` files under
  `~/.cursor/projects/<slug>/agent-transcripts/`.

This tool reads both, strips the noise that's only useful for the live
agent (attached file blobs, system reminders, environment dumps,
timestamps, …), and writes one Markdown file per chat. The output is
sized so a future LLM can `grep INDEX.md` first and only `read` the one
or two files it cares about, without burning tokens on context that
won't help it.

## Output layout

```
<out>/
  INDEX.md                                 # single-file directory of every session
  README.md                                # short usage hints
  <project_slug>/                          # one folder per workspace
    ide_<date>_<title>_<id8>.md            # IDE composer chats
    cli_<date>_<title>_<id8>.md            # Agent CLI transcripts
  _no_workspace/                           # IDE chats with no workspace metadata
```

Project slugs are normalized so the same workspace from the IDE side
and the CLI side land in the same folder (Cursor's own internal naming
is inconsistent across the two).

## Install

```bash
pip install .
# or, without installing:
python -m cursor_chat_export --help
```

Requires Python 3.11+ (uses `tomllib` from stdlib). No third-party
runtime dependencies.

## Usage

### Single source (autodetected from `$HOME`)

```bash
cursor-chat-export --out ~/cursor_archive
```

That's equivalent to:

```bash
cursor-chat-export \
  --db ~/.config/Cursor/User/globalStorage/state.vscdb \
  --projects ~/.cursor/projects \
  --out ~/cursor_archive
```

### Single source, somebody else's home

```bash
cursor-chat-export --home /home/alice --out /backup/alice/cursor
```

### Multi-source via TOML config

```bash
cursor-chat-export --config /etc/cursor-chat-export.toml
```

See [`examples/config.example.toml`](examples/config.example.toml).

### Environment-variable form

| Variable                 | Meaning                                   |
|--------------------------|-------------------------------------------|
| `CURSOR_EXPORT_HOME`     | Override `$HOME` for autodetection.       |
| `CURSOR_EXPORT_DB`       | Path to `state.vscdb`.                    |
| `CURSOR_EXPORT_PROJECTS` | Path to `~/.cursor/projects`.             |
| `CURSOR_EXPORT_OUT`      | Output directory.                         |

### All flags

```
--db PATH               state.vscdb path
--projects PATH         ~/.cursor/projects path
--home PATH             treat this dir as $HOME for autodetection
--out PATH              output directory (default: ./cursor_export)
--name NAME             label this source in the INDEX header
--config FILE           TOML file describing one or more sources
--max-text N            middle-truncate text bodies above N chars (default 6000)
--max-tool-result N     keep at most N chars from a tool result (default 300)
--lock FILE             PID lockfile (prevents overlapping runs)
--log-level LEVEL       debug | info | warning | error
--json                  emit a JSON summary on stdout
```

## Scheduling

The tool is **idempotent** (re-runs just overwrite the same files) and
**safe to run while Cursor is open** (the DB is opened read-only via
SQLite's WAL mode). That makes it cheap to run periodically.

### cron

See [`examples/crontab.example`](examples/crontab.example):

```cron
30 3 * * * /usr/bin/flock -n /tmp/cursor-chat-export.lock \
    /usr/local/bin/cursor-chat-export --out $HOME/cursor_archive --log-level warning
```

### systemd timer

See [`examples/systemd/`](examples/systemd/). Install as a user unit:

```bash
mkdir -p ~/.config/systemd/user
cp examples/systemd/cursor-chat-export.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now cursor-chat-export.timer
systemctl --user list-timers cursor-chat-export.timer
```

## How chats are rendered

Each Markdown file starts with a small metadata header, then
alternating `## U` (user) and `## A` (assistant) blocks. Specifically:

- `<attached_files>` blobs in user messages → `[attached] @path:lines`.
- `<git_diff_*>`, `<open_and_recently_viewed_files>`, `<system_*>`,
  `<environment_*>`, `<user_info>`, `<agent_*>` → `[xxx omitted]`.
- `<timestamp>` lines → removed entirely.
- Tool calls → one line: `[tool NAME args={...}]` + a `→ <result>`
  preview (default 300 chars).
- Bodies longer than `--max-text` are middle-truncated with a
  `... [omitted N chars] ...` marker.
- Bubbles that have nothing to show (no text, no tool, no thinking)
  are dropped — Cursor writes a lot of these.

## Safety

- The SQLite DB is opened **read-only** (`mode=ro`).
- We never touch `~/.cursor/projects/`.
- Output goes wherever you ask; the tool will not write outside `--out`.
- Bug reports / PRs welcome.

## License

MIT. See [LICENSE](LICENSE).
