# Changelog

All notable changes to **murmurs** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Added [CONTRIBUTORS.md](CONTRIBUTORS.md) (linked from `README.md`) listing project maintainers and prior-art acknowledgments.
- Added an explicit **Unofficial & Unaffiliated — Trademark Notice** at the top of `README.md` and `docs/mcp.md` disclaiming any affiliation with Apple Inc. or rights in Apple trademarks, with links to official Apple documentation.
- Enabled strict `main` branch protection ruleset (no force pushes, no branch deletion, PR required before merging, and strict required CI checks).

### Fixed
- **SQLite FTS5 cache safety & concurrency (`store.py`)**: dedicated `murmurs-index.sqlite` / `murmurs-index-all.sqlite` (isolating `--include-deleted`), explicit ownership/library metadata checks refusing to overwrite non-murmurs DBs or unlink locked DBs, atomic snapshot+sync+read under `.murmurs.lock`, O(log N) rowid-keyed FTS5 deletes, `PRAGMA secure_delete = ON` + FTS5 `'optimize'` on prune, legacy v0.1 cache cleanup, SQL `JOIN` eliminating `IN (...)` limits, exact substring quoted search via `instr()`, and `remove_diacritics 0` accent consistency.
- **Parser & subtitle hardening (`tsrp.py`, `export.py`)**: rejected `NaN`/`Infinity` JSON constants and guarded `OverflowError`/`RecursionError`, aligned QuickTime `meta` detection across `_iter_boxes`/`_walk_file`/`_extract_qta_meta` with `mdta` namespace verification, added hard word (`18`) and duration (`7s`) cue bounds + monotonic clamping for unpunctuated subtitles, WebVTT HTML/arrow escaping, single-line Markdown headings, unambiguous JSON signatures with `EXTRACTOR_VERSION`, symlink-safe output handling, and murmurs-owned-only pruning.
- **CLI, `doctor`, and publish workflow (`cli.py`, `doctor.py`, `publish.yml`)**: validated non-negative limits/offsets/context and `start <= end`, returned exit code `1` on `show --format srt|vtt` without a transcript, added FTS5/file-ancestor/index-mode/MCP-config checks to `doctor`, and verified tag/version match, full 100% coverage tests, and sdist+wheel smoke tests in `publish.yml`.

## [0.2.0] - 2026-12-08

### Added
- **Recently Deleted exclusion (`ZEVICTIONDATE`) & title fallback (`ZCUSTOMLABELFORSORTING`)** in `library.py`: recordings in Apple Voice Memos' Recently Deleted trash are now excluded by default (opt in with `include_deleted=True` / `--include-deleted`), and `Recording` exposes `deleted_at`.
- **Native QuickTime `.qta` box-seeking (`tsrp.py`)**: parses `meta → keys + ilst → data` atoms keyed `com.apple.VoiceMemos.tsrp` via pure seeking without reading audio streams (keeping bounded metadata window fallback).
- **Full SubRip (`.srt`), WebVTT (`.vtt`), and Markdown (YAML frontmatter) export formats** (`export.py`, `tsrp.Cue`, `tsrp.cues`, `cli.py`):
  - `murmurs export --format json|md|vtt|srt` with incremental manifest tracking.
  - `murmurs show --format text|json|md|vtt|srt` (with `--start`/`--end` slicing).
- **Single-snapshot stdlib SQLite FTS5 cache (`store.py`)**: replaces per-file JSON scans with `<cache>/index.sqlite` (`0600`) using SQLite FTS5 (`unicode61`) over timestamp-stripped text and one `CloudRecordings.db` snapshot per operation.
- **`murmurs doctor` diagnostic command (`doctor.py`)**: read-only preflight check for Python, Full Disk Access, database schema, cache permissions, `[mcp]` extra, and Claude/Codex/Antigravity installation status.
- **PyPI Trusted Publishing workflow** (`.github/workflows/publish.yml`) for zero-clone `uvx --from "murmurs[mcp]" murmurs mcp` releases, plus a companion local transcription recipe (`get_audio_path` + `whisper-mcp`) in `docs/mcp.md`.

## [0.1.0] - 2026-12-08

First public release of **murmurs**.

### Added
- **Read-only Apple Voice Memos reader (`library.py`)**:
  - Opens `CloudRecordings.db` with SQLite `mode=ro` and snapshots via SQLite's Online Backup API into a temporary directory that is immediately deleted.
  - Validates required Core Data columns and fails closed with `AppleSchemaChanged` on schema drift.
  - Infers recording local UTC offset (rounded to 15 minutes) from Apple's timestamped filename.
- **On-device transcript extractor (`tsrp.py`)**:
  - Seeks ISO-BMFF `tsrp` boxes in `.m4a` recordings without loading audio payloads into memory.
  - Falls back to QuickTime metadata sentinel scanning for `.qta` recordings (handling either JSON key order, 64-bit extended boxes, ISO and QuickTime `meta` boxes, and both `runs`/`attributeTable` and legacy flat-list transcript schemas).
  - Groups timed words into readable paragraphs on pauses (`>= 1500 ms`) or sentence boundaries after `120` words.
- **Incremental local cache & query layer (`export.py`, `store.py`)**:
  - Writes one `0600` JSON file per memo inside `0700` directories with `.skipped.json` caching for non-transcribed recordings.
  - `Store` high-level API for `stats`, `list`, `find`, `get` (with `start_s`/`end_s` slicing and `offset_chars` paging), `search` (multi-word or `"exact phrase"`), and `refresh`.
- **CLI (`cli.py`)**:
  - Subcommands: `status`, `list`, `search`, `show`, `export`, and `mcp`, plus `--version`, `--library`, and `--cache` (`MURMURS_CACHE`).
- **Read-only MCP Server (`mcp_server.py`, optional `murmurs[mcp]` extra)**:
  - Five read-only annotated tools (`readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, `openWorldHint=False`): `library_status`, `list_memos`, `search_memos`, `get_memo`, `get_audio_path`.
  - Read-only MCP resource `murmurs://status`.
  - Four built-in MCP prompts: `voice_memos`, `memo_summary`, `memo_search`, `memo_actions`.
- **Slash Commands, Agent Skill & Multi-Agent Installer**:
  - Four slash commands (`commands/`): `/voice-memos`, `/memo-summary`, `/memo-search`, `/memo-actions`.
  - Portable [Agent Skill](skills/apple-voice-memos/SKILL.md) (`apple-voice-memos`).
  - Multi-agent `install.sh` configuring **Claude Code**, **OpenAI Codex**, and **Google Antigravity (`agy`)**.
- **Documentation, CI & Community Standards**:
  - Custom widescreen header banner (`assets/header.png`), full `docs/` suite, `ROADMAP.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `AGENTS.md`, `robots.txt`, GitHub Actions CI, monthly Dependabot, and 100% statement & branch test coverage using synthetic data only.

[0.2.0]: https://github.com/thoughtpunch/murmurs/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/thoughtpunch/murmurs/releases/tag/v0.1.0
