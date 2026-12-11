# Architecture

`murmurs` is designed around three constraints: **strict read-only safety**, **zero core runtime dependencies**, and **fast incremental access** to large Voice Memos libraries.

## Data Flow

```mermaid
flowchart LR
    DB["Apple CloudRecordings.db\n(read-only)"] -->|"SQLite Online Backup API"| SNAP["Temp Snapshot DB\n(deleted immediately)"]
    AUDIO["Apple Audio Files\n(.m4a / .qta)"] -->|"Seek tsrp (.m4a)\nor QuickTime keys/ilst (.qta)"| TSRP["tsrp.py\nWord, Cue & Paragraph Parser"]
    SNAP --> LIB["library.py\nRecording List\n(excludes Recently Deleted)"]
    LIB --> STORE["store.py\nSingle-Snapshot Sync"]
    TSRP --> STORE
    STORE -->|"0600 murmurs-index.sqlite\n+ FTS5"| CACHE["Local SQLite FTS5 Cache\n~/Library/Caches/murmurs"]
    LIB --> EXP["export.py\nJSON / Markdown / VTT / SRT"]
    TSRP --> EXP
    CACHE --> CLI["CLI (murmurs)"]
    CACHE --> PY["Python API (Store)"]
    CACHE --> MCP["MCP Server (stdio)\nClaude / Codex / Antigravity"]
```

## 1. Safe Database Reading (`library.py`)

Apple Voice Memos keeps its live Core Data SQLite database in WAL mode at:

```text
~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/CloudRecordings.db
```

Copying SQLite WAL files byte-by-byte while Voice Memos is open can produce corrupt reads. Instead, `murmurs`:
1. Probes readability directly via `open()` first to give a clear Full Disk Access message on `PermissionError` or missing-file error on `FileNotFoundError`.
2. Opens the database with a percent-encoded `file:...?mode=ro` URI and uses SQLite's **Online Backup API** (`source.backup(target)`) with backoff retries to snapshot into a private temporary directory.
3. Validates required Core Data columns in `ZCLOUDRECORDING` and `ZFOLDER` via `PRAGMA table_info(...)` (failing closed with `AppleSchemaChanged`), excludes recordings in **Recently Deleted** (`ZEVICTIONDATE IS NOT NULL`) by default, and validates `ZPATH` and `ZUNIQUEID` containment strictly within the library root.
4. Converts Core Data timestamps (seconds since `2001-01-01T00:00:00Z`) to UTC and infers each recording's original local UTC offset (rounded to 15 minutes) from Apple's timestamped filename (`YYYYMMDD HHMMSS-XXXX.m4a`).
5. Removes the temporary snapshot directory in a `finally` block.

## 2. Transcript Extraction (`tsrp.py`)

Apple embeds on-device transcripts directly inside each recording in two container formats — both extracted by **pure box-seeking without reading audio streams**:

- **`.m4a` (ISO-BMFF):** Stored inside a `tsrp` box nested under `moov → trak → udta → tsrp` (or `meta`). `_walk_file()` seeks over box headers without reading the large `mdat` audio stream, reading only the tiny `tsrp` payload.
- **`.qta` (QuickTime Audio):** Stored inside `moov → trak → meta` (or `moov → meta`) using QuickTime `keys` + `ilst` + `data` atoms keyed `com.apple.VoiceMemos.tsrp`. `_extract_qta_meta()` reads the 1-based key index from `keys`, seeks directly to the matching `ilst` item's `data` atom, and parses its UTF-8 JSON payload.
- **Bounded fallback:** If neither structured box matches (e.g., modified files), `extract()` scans bounded leading/trailing metadata windows (`MAX_FALLBACK_BYTES = 16 MiB`) for JSON sentinels (`{"attributedString":` or `{"locale":`) with a `4 MiB` brace-matching cap.

Words (`Word(text, start_ms, end_ms)`) are grouped into timed cues (`Cue(start_ms, end_ms, text)`) for SubRip (`.srt`) / WebVTT (`.vtt`) subtitles and into paragraphs (`paragraphs()`) for text/JSON/Markdown.

## 3. Single-Snapshot SQLite FTS5 Cache (`store.py`)

`Store` maintains a single-file SQLite FTS5 index at `~/Library/Caches/murmurs/murmurs-index.sqlite` (and a separate `murmurs-index-all.sqlite` when `--include-deleted` is passed) with mode `0600` inside a `0700` directory, coordinated with `fcntl.flock` on `.murmurs.lock`:

- Both the `CloudRecordings.db` snapshot and cache read/write happen atomically under the cache directory lock, preventing out-of-order overwrites or cross-process races.
- `PRAGMA secure_delete = ON` and FTS5 `'optimize'` scrub deleted transcript content from SQLite free pages and FTS segments on prune; upgrading from `v0.1` automatically cleans legacy per-file JSON cache entries.
- Each call takes **at most one** snapshot of `CloudRecordings.db`, diffs unambiguous JSON signatures (covering extractor version, metadata, and audio stat) against `memos`, and parses only new or changed recordings.
- Deleted memos are removed from both `memos` and `memos_fts`; offloaded or untranscribed memos retain lightweight metadata in `memos` with `has_transcript = 0` and no FTS entry.
- `memos_fts` indexes timestamp-stripped `plain_text` using `fts5(tokenize='unicode61 remove_diacritics 0')` keyed by integer `rowid` for O(log N) updates, joined directly with `memos` on multi-word search (while quoted phrases use exact case-insensitive substring matching via SQLite `instr()`).

## 4. Multi-Format Export (`export.py`)

`murmurs export` writes incremental `0600` files in four formats:
- `json` (`schema: 2`), `md` (YAML frontmatter + timestamped paragraphs), `vtt` (WebVTT with millisecond cues), and `srt` (SubRip with millisecond cues).

## 5. MCP Server (`mcp_server.py`) & Diagnostics (`doctor.py`)

- `mcp_server.py` (optional `murmurs[mcp]` extra) exposes 5 read-only annotated tools, `murmurs://status`, and 4 MCP prompts over local stdio.
- `doctor.py` (stdlib only) provides read-only preflight checks for Python, Full Disk Access, schema health, cache permissions, `[mcp]` availability, and installed agent clients.
