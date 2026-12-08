# AGENTS.md

Guidelines for AI coding agents working in `thoughtpunch/murmurs`.

## Project Overview

`murmurs` is a read-only macOS Python library, CLI, Agent Skill, slash command collection, and stdio MCP server for reading, searching, and exporting Apple Voice Memos and their on-device transcripts (`.m4a` and `.qta`).

## Non-Negotiable Rules

1. **Never read or commit real user Voice Memos.** All development tests, fixtures, and examples must use synthetic SQLite databases and synthetic `.m4a`/`.qta` payloads created in temporary directories.
2. **Core stays zero-dependency.** Modules in `src/murmurs/` other than `mcp_server.py` must only import from the Python 3.10+ standard library.
3. **Strictly read-only on Apple's library.** Never write to `CloudRecordings.db` or audio files. Always read via SQLite `mode=ro` + Online Backup API snapshot.
4. **Never invent speaker attribution.** Preserve `"speakers": "not identified"` in outputs and prompt instructions.
5. **Maintain 100% test coverage and clean lint.** Every change must pass:
   - `uv run ruff check src tests`
   - `uv run pytest --cov=src/murmurs --cov-branch --cov-report=term-missing` (100% enforced)
   - `python3 -m unittest discover -s tests -v`

## Repository Layout

- `src/murmurs/` — Python package (`library.py`, `tsrp.py`, `export.py`, `store.py`, `cli.py`, `mcp_server.py`)
- `tests/` — Synthetic unit and end-to-end stdio MCP integration tests
- `commands/` — Slash commands (`/voice-memos`, `/memo-summary`, `/memo-search`, `/memo-actions`)
- `skills/apple-voice-memos/` — Agent Skill (`SKILL.md`)
- `docs/` — End-user and architecture documentation
- `ROADMAP.md` — Planned milestones and explicit non-goals
- `install.sh` — Multi-agent installer for Claude Code, OpenAI Codex, and Google Antigravity (`agy`)
