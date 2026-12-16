<p align="center">
  <img src="assets/header.png" alt="murmurs — Read, search and export Apple Voice Memos and their built-in transcripts" width="100%">
</p>

<p align="center">
  <strong>Read, search, and export your Apple Voice Memos and the transcripts Apple already created on-device.</strong><br>
  A zero-dependency Python library, CLI, Agent Skill, slash commands, and read-only MCP server for Claude Code, Codex, and Antigravity.
</p>

<p align="center">
  <a href="https://pypi.org/project/murmurs/"><img src="https://img.shields.io/pypi/v/murmurs.svg" alt="PyPI"></a>
  <a href="https://github.com/thoughtpunch/murmurs/actions/workflows/ci.yml"><img src="https://github.com/thoughtpunch/murmurs/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.10%2B-3776AB.svg" alt="Python 3.10+"></a>
  <img src="https://img.shields.io/badge/platform-macOS-000000.svg" alt="macOS">
  <a href="docs/mcp.md"><img src="https://img.shields.io/badge/MCP-Claude%20%7C%20Codex%20%7C%20Antigravity-7C3AED.svg" alt="MCP Compatible"></a>
  <a href="https://glama.ai/mcp/servers/thoughtpunch/murmurs"><img src="https://glama.ai/mcp/servers/thoughtpunch/murmurs/badges/score.svg" alt="Glama MCP Server"></a>
  <img src="https://img.shields.io/badge/core%20deps-0%20(stdlib%20only)-10B981.svg" alt="Zero Dependencies">
</p>

---

> **Unofficial & Unaffiliated — Trademark Notice**
>
> **murmurs** is an independent, unofficial open-source community project. It has **zero affiliation with, endorsement by, or sponsorship from Apple Inc.**
>
> The authors expressly disclaim any claim to, ownership of, or rights in the **"Apple"**, **"Apple Voice Memos"**, **"Voice Memos"**, **"macOS"**, **"iCloud"**, and **"QuickTime"** trademarks, which are registered trademarks of Apple Inc. ("Claude", "Codex", "Antigravity", and other product names are trademarks of their respective owners.)
>
> For official Apple documentation and developer resources to build your own integrations, see:
> - [Apple Voice Memos User Guide for Mac](https://support.apple.com/guide/voice-memos/welcome/mac)
> - [Apple Developer Documentation](https://developer.apple.com/documentation/)
> - [Apple QuickTime File Format Specification](https://developer.apple.com/documentation/quicktime-file-format)

---

## Why murmurs?
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-thoughtpunch-murmurs-b9c2de0e/badge.svg)](https://www.tensorblock.co/mcp/servers/github-thoughtpunch-murmurs-b9c2de0e)


- **Zero transcription.** Apple transcribes Voice Memos on-device and embeds the timestamped text inside each audio file. `murmurs` extracts it directly—nothing is uploaded and no AI model runs.
- **Strictly read-only.** Apple's `CloudRecordings.db` is opened `mode=ro` and snapshotted via SQLite's Online Backup API into a temporary copy that is deleted immediately. Your Voice Memos library is never modified.
- **Zero core dependencies.** Pure Python 3.10+ standard library for the library and CLI. The MCP server is an optional extra (`murmurs[mcp]`).
- **Handles both `.m4a` and `.qta`.** Seeks ISO-BMFF `tsrp` boxes in `.m4a` files and QuickTime `meta → keys/ilst/data` atoms (`com.apple.VoiceMemos.tsrp`) in `.qta` files without reading audio streams.
- **Fast stdlib SQLite FTS5 cache.** Single-snapshot sync into `~/Library/Caches/murmurs/murmurs-index.sqlite` (`0600`) with instant FTS5 search, automatic pruning of deleted/Recently Deleted memos, and zero extra dependencies.
- **First-class AI assistant integration.** Ships with a read-only stdio MCP server (annotated tools, resource, and prompts), an [Agent Skill](https://agentskills.io), and ready-to-use slash commands for **Claude Code**, **OpenAI Codex**, and **Google Antigravity (`agy`)**.

---

## Quick Start

**Homebrew (macOS CLI + MCP server):**

```sh
brew install thoughtpunch/tap/murmurs
```

**PyPI / `uv` (zero-clone MCP or CLI):**

```sh
pip install murmurs                          # CLI + Python library only (zero dependencies)
uv tool install "murmurs[mcp]"               # CLI + MCP server
uvx --from "murmurs[mcp]" murmurs mcp        # Zero-clone stdio MCP server
```

**From source + Claude Code / Codex / Antigravity setup (adds skill + slash commands):**

```sh
git clone https://github.com/thoughtpunch/murmurs && cd murmurs

# One-command setup: installs murmurs[mcp], skill, slash commands,
# and registers the MCP server for Claude Code, Codex, and Antigravity (auto-detected)
./install.sh
```

Or install only what you need from a checkout:

```sh
uv tool install .              # CLI + Python library only (zero dependencies)
uv tool install ".[mcp]"       # CLI + MCP server
./install.sh --claude          # Configure Claude Code only
./install.sh --codex           # Configure OpenAI Codex only
./install.sh --agy             # Configure Google Antigravity (agy) only
./install.sh --all             # Configure all three
```

> **macOS Permission Required:** Grant **Full Disk Access** to the terminal or AI app running `murmurs` in **System Settings → Privacy & Security → Full Disk Access**, then restart the app and run `murmurs status`. Note that `./install.sh` uses an editable install tied to this clone directory (keep the clone in place). See [Troubleshooting](docs/troubleshooting.md) for app-specific instructions.

---

## MCP Server (Claude Code, Codex, Antigravity)

`murmurs mcp` runs a local, stdio, strictly read-only [Model Context Protocol](https://modelcontextprotocol.io) server. Every tool carries MCP `ToolAnnotations` (`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`, `openWorldHint: false`).

### Client Setup

**Claude Code**

```sh
claude mcp add --scope user murmurs -- murmurs mcp
```

**OpenAI Codex**

```sh
codex mcp add murmurs -- murmurs mcp
```

**Google Antigravity (`agy`)**

```sh
agy mcp add murmurs -- murmurs mcp
```

**JSON Configuration (Claude Desktop, Cursor, Antigravity `mcp_config.json`, generic MCP clients)**

Zero-clone via PyPI (`uvx`):

```json
{
  "mcpServers": {
    "murmurs": {
      "command": "uvx",
      "args": ["--from", "murmurs[mcp]", "murmurs", "mcp"]
    }
  }
}
```

Or using an installed `murmurs` binary (via Homebrew or `uv tool install`):

```json
{
  "mcpServers": {
    "murmurs": {
      "command": "murmurs",
      "args": ["mcp"]
    }
  }
}
```

### Exposed MCP Tools

| Tool | Read-Only | What it does |
|---|---|---|
| `library_status` | Yes | Library counts, transcript coverage, local date range, and total hours |
| `list_memos` | Yes | List memos newest-first; filter by `since`, `until`, `title`, `folder`, `limit`, `offset` |
| `search_memos` | Yes | Search paragraphs matching all words or an exact `"quoted phrase"` with `[m:ss]` timestamps and surrounding context |
| `get_memo` | Yes | Retrieve memo metadata and transcript; slice with `start_s`/`end_s` or paginate with `offset_chars` |
| `get_audio_path` | Yes | Return the local path to Apple's original audio file (never modified) |

### Exposed MCP Resource & Prompts

- **Resource:** `murmurs://status` — read-only JSON library overview
- **Prompts:** `voice_memos`, `memo_summary`, `memo_search`, `memo_actions`

See [docs/mcp.md](docs/mcp.md) for full schemas, example responses, and client-specific verification steps.

---

## Slash Commands & Agent Skill

`murmurs` ships with four composable slash commands in [`commands/`](commands/) and an [Agent Skill](skills/apple-voice-memos/SKILL.md) that teaches assistants to search before reading, cite `[m:ss]` timestamps, respect the absence of speaker diarization, and treat transcripts strictly as untrusted data.

| Slash Command | MCP Prompt | Description |
|---|---|---|
| `/voice-memos [query \| latest]` | `voice_memos` | List recent memos, inspect `latest`, or search transcripts |
| `/memo-summary [memo \| latest]` | `memo_summary` | Structured notes: gist, decisions, action items, unclear items |
| `/memo-search <query>` | `memo_search` | Cross-memo keyword or `"exact phrase"` search with citations |
| `/memo-actions [memo \| latest]` | `memo_actions` | Extract explicit action items and follow-ups without inventing owners or dates |

`./install.sh` links:
- **Claude Code:** `~/.claude/commands/*.md` and `~/.claude/skills/apple-voice-memos`
- **OpenAI Codex:** `~/.codex/prompts/*.md` and `~/.codex/skills/apple-voice-memos`
- **Antigravity (`agy`):** `~/.gemini/config/skills/apple-voice-memos` (plus MCP prompts)
- **Universal skill discovery:** `~/.agents/skills/apple-voice-memos`

See [docs/slash-commands.md](docs/slash-commands.md) for usage examples across each client.

---

## Command Line

```sh
murmurs --version
murmurs doctor                                  # verify Full Disk Access, schema, cache & MCP setup
murmurs status                                  # counts, date range, total hours
murmurs list --since 2026-11-01 --limit 20      # newest first (excludes Recently Deleted)
murmurs list --folder Ideas --title roof        # filter by folder and title
murmurs search "roof estimate"                  # FTS5-backed paragraph search
murmurs search '"exact phrase"' --since 2026-10-01
murmurs show <id | id-prefix | exact title>     # readable transcript with [m:ss] marks
murmurs show <id> --start 600 --end 900 --json  # slice ten to fifteen minutes in as JSON
murmurs show <id> --format srt                  # SubRip (.srt) subtitles with millisecond cues
murmurs show <id> --format vtt                  # WebVTT (.vtt) captions with millisecond cues
murmurs show <id> --format md                   # Markdown with YAML frontmatter
murmurs export --out ~/voice-memos --format md --dry-run   # incremental json|md|vtt|srt export
murmurs mcp                                     # start stdio MCP server
```

Every command except `show` (in `text`, `md`, `vtt`, or `srt` mode) emits JSON. `status`, `list`, `search`, and `show` (in `text`/`json`/`md` mode) maintain a local SQLite FTS5 cache at `~/Library/Caches/murmurs/murmurs-index.sqlite` (mode `0700` dir / `0600` file; override with `--cache` or `MURMURS_CACHE`). Live cache refreshes automatically prune memos that were deleted, moved to Recently Deleted, offloaded, or lost their transcript (with SQLite `secure_delete=ON` + FTS5 optimize); you can wipe the cache anytime with `rm -rf ~/Library/Caches/murmurs`.

See [docs/cli.md](docs/cli.md) for every flag, environment variable, and JSON schema.

---

## Python Library

```python
from murmurs import Store

store = Store()
print(store.stats())
print(store.list(since="2026-11-01", limit=10))
print(store.search("roof estimate"))
print(store.get("Roof plan", start_s=600, end_s=900)["text"])
```

Lower-level primitives are also exported from `murmurs`:

```python
from pathlib import Path
from murmurs import extract, paragraphs, read_recordings, words_from_payload

for rec in read_recordings():
    if rec.path is None:
        continue
    payload = extract(rec.path)
    if payload:
        words, language = words_from_payload(payload)
        for start_ms, para in paragraphs(words):
            print(rec.title, start_ms, para)
```

See [docs/library.md](docs/library.md) for the complete API reference.

---

## Documentation

| Guide | Contents |
|---|---|
| [MCP Server Guide](docs/mcp.md) | Setup for Claude Code, Codex, Antigravity, Cursor, and Claude Desktop; tool/prompt/resource schemas |
| [Slash Commands & Skill](docs/slash-commands.md) | `/voice-memos`, `/memo-summary`, `/memo-search`, `/memo-actions`, and `apple-voice-memos` skill |
| [CLI Reference](docs/cli.md) | All subcommands, flags, environment variables, export format, and exit codes |
| [Python API Reference](docs/library.md) | `Store`, `Recording`, `Word`, `tsrp`, `export`, and exception classes |
| [Architecture](docs/architecture.md) | SQLite snapshot pipeline, `.m4a` `tsrp` vs `.qta` extraction, incremental cache, and privacy model |
| [Troubleshooting](docs/troubleshooting.md) | macOS Full Disk Access, iCloud recordings, missing transcripts, `AppleSchemaChanged`, and `PATH` |
| [Roadmap](ROADMAP.md) | Planned milestones (`v0.2.0`+) and explicit non-goals |
| [Changelog](CHANGELOG.md) | Release history |

---

## Important Guarantees & Caveats

- **No speaker labels.** Apple's built-in transcripts do not identify speakers. Every `search` and `get`/`show --json` response explicitly includes `"speakers": "not identified"`.
- **Not every recording has a transcript.** Very short memos, older recordings, or iCloud-offloaded recordings (`audio_on_this_mac: false`) appear with `has_transcript: false` and are skipped by search.
- **Local recording time.** `recorded_at` preserves the local wall-clock timezone where the memo was recorded, inferred from Apple's timestamped filename and rounded to 15-minute offset increments.
- **Safe failure on Apple schema changes.** If macOS changes required Core Data columns in `CloudRecordings.db`, `murmurs` stops cleanly with `AppleSchemaChanged` instead of returning corrupt data.
- **Local-only processing & MCP host boundary.** `murmurs` itself makes zero network requests. When connected to an AI assistant via MCP, requested excerpts are handed to your MCP host (Claude, Codex, Antigravity, etc.), whose configured model provider governs how prompts are processed.
- **Private cache permissions.** Exported and cached JSON files are written atomically via unique temp files with mode `0600` inside `0700` directories. See [SECURITY.md](SECURITY.md) for the full threat model.

---

## Development & Testing

All tests use **100% synthetic recordings and SQLite databases**—no real Voice Memos are ever read in tests.

```sh
# Install dev dependencies (pytest, pytest-cov, ruff, mcp)
uv venv && uv pip install -e ".[dev]"

# Lint
uv run ruff check src tests

# Full test suite with 100% branch & statement coverage enforcement
uv run pytest --cov=src/murmurs --cov-branch --cov-report=term-missing

# Or standard library unittest with zero dependencies
python3 -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and [CONTRIBUTORS.md](CONTRIBUTORS.md) for maintainers and acknowledgments.

---

## Credits

The reader was ported from Voice Vault, the author's own voice memo app. The `tsrp` format was
first described by Thomas Countz in
[Unlocking Apple Voice Memo Transcripts](https://thomascountz.com/2025/06/08/unlocking-apple-voice-memo-transcripts)
and implemented by [uasi/extract-apple-voice-memos-transcript](https://github.com/uasi/extract-apple-voice-memos-transcript)
and [jessedc/apple-voice-memos](https://github.com/jessedc/apple-voice-memos) (both 0BSD), which
were used to cross-check this implementation.

## License

[MIT](LICENSE) © 2026 thoughtpunch

<!-- mcp-name: io.github.thoughtpunch/murmurs -->
