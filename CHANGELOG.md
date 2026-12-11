# Changelog

All notable changes to **murmurs** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.2] - 2026-12-09

### Added
- **Official MCP Registry & Glama Directory Metadata (`server.json`, `glama.json`, `README.md`):**
  - Added `server.json` manifest (`io.github.thoughtpunch/murmurs`) validated against Official MCP Registry schema `2025-12-11` for PyPI (`uvx`) stdio execution.
  - Added `<!-- mcp-name: io.github.thoughtpunch/murmurs -->` PyPI ownership verification marker and live Glama score badge in `README.md`.
  - Added `glama.json` maintainer manifest (`thoughtpunch`) for Glama MCP directory verification.

### Changed
- Updated repository hero header (`assets/header.png`) to the Swiss/industrial schematic style matching the `thoughtpunch` MCP family.

### Documentation
- Added live [PyPI](https://pypi.org/project/murmurs/) badge, `pip install murmurs`, `uv tool install "murmurs[mcp]"`, zero-clone `uvx --from "murmurs[mcp]" murmurs mcp`, and Homebrew (`brew install thoughtpunch/tap/murmurs`) setup instructions across `README.md` and `docs/mcp.md`.

## [0.2.1] - 2026-12-09

### Added
- **Live PyPI package (`murmurs` 0.2.1)** published via OIDC Trusted Publishing at [pypi.org/project/murmurs](https://pypi.org/project/murmurs/), enabling zero-clone `uvx --from "murmurs[mcp]" murmurs mcp` and `pip install murmurs`.
- **Homebrew Tap (`thoughtpunch/homebrew-tap`)**: installable on macOS with `brew install thoughtpunch/tap/murmurs` (verified with `brew test`).
- **Post-publish PyPI `uvx` & live MCP stdio protocol smoke job** (`verify-uvx`) in `.github/workflows/publish.yml` with 120s PyPI propagation backoff, verifying both `murmurs --version` and a full `initialize` / `tools/list` / `library_status` MCP handshake against synthetic paths.
- **Automated Homebrew tap PR job** (`update-homebrew-tap`) in `.github/workflows/publish.yml` verifying PyPI sdist SHA-256 continuity against the workflow's built `dist` artifact before updating `thoughtpunch/homebrew-tap`, plus Homebrew install docs in `README.md`.
- **100% synthetic terminal demo generator** (`scripts/build_demo_library.py` and `docs/demo.tape`) with isolated config dirs and `scripts/` lint coverage in CI.
- **OpenSpec project setup** (`openspec/config.yaml` and `openspec/changes/distribution-homebrew-and-uvx/`).

### Changed
- Deduplicated `macos-latest` CI matrix to Python 3.12 while retaining full Python 3.10–3.13 Linux and zero-dep core test coverage to prevent macOS arm64 runner queue timeouts.
- Updated CLI (`cli.py`) and `mcp_server.py` MCP extra install hints to `uv tool install 'murmurs[mcp]'` and `uvx --from 'murmurs[mcp]' murmurs mcp`.
- Corrected stale `index.sqlite` references across `README.md`, `ROADMAP.md`, and `docs/` to `murmurs-index.sqlite`.

## [0.2.0] - 2026-12-09

### Added
- **Recently Deleted exclusion (`ZEVICTIONDATE`) & title fallback (`ZCUSTOMLABELFORSORTING`)** in `library.py`: recordings in Apple Voice Memos' Recently Deleted trash are now excluded by default (opt in with `include_deleted=True` / `--include-deleted`), and `Recording` exposes `deleted_at` (surfaced in `summary()` when present).
- **Native QuickTime `.qta` box-seeking (`tsrp.py`)**: parses `meta → keys + ilst → data` atoms keyed `com.apple.VoiceMemos.tsrp` (verifying `mdta` namespace and handling both QuickTime and ISO `meta` boxes) via pure seeking without reading audio streams, keeping bounded metadata window fallback.
- **Full SubRip (`.srt`), WebVTT (`.vtt`), and Markdown (YAML frontmatter) export formats** (`export.py`, `tsrp.Cue`, `tsrp.cues`, `cli.py`):
  - `murmurs export --format json|md|vtt|srt` with incremental manifest tracking (`.exported.<fmt>.json`).
  - `murmurs show --format text|json|md|vtt|srt` (with `--start`/`--end` slicing, WebVTT escaping, single-line Markdown headings, and hard word/duration subtitle cue limits).
- **Single-snapshot stdlib SQLite FTS5 cache (`store.py`)**: dedicated `murmurs-index.sqlite` / `murmurs-index-all.sqlite` (`0600`) with O(log N) rowid-keyed FTS5 (`unicode61 remove_diacritics 0`), single SQL `JOIN` search, exact substring quoted phrase matching via `instr()`, `PRAGMA secure_delete = ON` + FTS5 `'optimize'` on prune, and automatic legacy v0.1 per-file cache cleanup.
- **`murmurs doctor` diagnostic command (`doctor.py`)**: read-only preflight check for Python, SQLite FTS5, Full Disk Access, database schema, cache/index permissions, `[mcp]` (`mcp>=2.3`) availability, and Claude/Codex/Antigravity client configuration.
- **PyPI Trusted Publishing workflow** (`.github/workflows/publish.yml`) verifying tag/version parity, full 100% coverage test suite, and wheel + sdist smoke tests before OIDC publishing, plus a companion local transcription recipe (`get_audio_path` + `whisper-mcp`) in `docs/mcp.md`.
- **Governance & Trademark Transparency**: added [CONTRIBUTORS.md](CONTRIBUTORS.md), an explicit **Unofficial & Unaffiliated — Trademark Notice** at the top of `README.md` and `docs/mcp.md`, and strict `main` branch protection ruleset.

### Fixed
- **Cache ownership, concurrency & safety (`store.py`, `export.py`)**: refuses to overwrite non-murmurs SQLite databases or unlink locked DBs; performs snapshot + sync + read atomically inside `.murmurs.lock`; clears stale cached transcripts when audio becomes unreadable; preserves unrelated user files and temporarily unreadable exports during `export.run(prune=True)`; rejects symlinked output dirs and lock files without chmodding pre-existing shared directories.
- **Parser & CLI resilience (`tsrp.py`, `library.py`, `cli.py`, `mcp_server.py`)**: rejects `NaN`/`Infinity` JSON constants; isolates `OverflowError`/`RecursionError` per recording; guards non-numeric `ZDATE`/`ZEVICTIONDATE`/`ZDURATION` rows; validates non-negative `limit`/`offset`/`context` and `start <= end`; returns exit code `1` on `show --format srt|vtt` without a transcript; bumps `EXTRACTOR_VERSION = 3` in unambiguous JSON signatures so v0.1 negative `.skipped.json` entries never suppress v0.2 `.qta` extraction.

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

[Unreleased]: https://github.com/thoughtpunch/murmurs/compare/v0.2.2...HEAD
[0.2.2]: https://github.com/thoughtpunch/murmurs/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/thoughtpunch/murmurs/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/thoughtpunch/murmurs/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/thoughtpunch/murmurs/releases/tag/v0.1.0
