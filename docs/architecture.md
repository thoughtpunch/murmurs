# Architecture

`murmurs` is designed around three constraints: **strict read-only safety**, **zero core runtime dependencies**, and **fast incremental access** to large Voice Memos libraries.

## Data Flow

```mermaid
flowchart LR
    DB["Apple CloudRecordings.db\n(read-only)"] -->|"SQLite Online Backup API"| SNAP["Temp Snapshot DB\n(deleted immediately)"]
    AUDIO["Apple Audio Files\n(.m4a / .qta)"] -->|"Seek tsrp box (.m4a)\nor Sentinel scan (.qta)"| TSRP["tsrp.py\nWord & Paragraph Parser"]
    SNAP --> LIB["library.py\nRecording List"]
    LIB --> EXP["export.py\nIncremental Cache Writer"]
    TSRP --> EXP
    EXP -->|"0600 JSON + .skipped.json"| CACHE["Local Text Cache\n~/Library/Caches/murmurs"]
    CACHE --> STORE["store.py\nlist / search / get / stats"]
    STORE --> CLI["CLI (murmurs)"]
    STORE --> PY["Python API (Store)"]
    STORE --> MCP["MCP Server (stdio)\nClaude / Codex / Antigravity"]
```

## 1. Safe Database Reading (`library.py`)

Apple Voice Memos keeps its live Core Data SQLite database in WAL mode at:

```text
~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/CloudRecordings.db
```

Copying SQLite WAL files byte-by-byte while Voice Memos is open can produce corrupt reads. Instead, `murmurs`:
1. Verifies readability up front to give a clear Full Disk Access message on `PermissionError`.
2. Opens the database with `sqlite3.connect(f"file:{src}?mode=ro", uri=True)` and uses SQLite's **Online Backup API** (`source.backup(target)`) with backoff retries to snapshot into a private temporary directory.
3. Validates that every required column in `ZCLOUDRECORDING` and `ZFOLDER` is present via `PRAGMA table_info(...)`. If Apple changes the schema, `murmurs` fails closed with `AppleSchemaChanged`.
4. Converts Core Data timestamps (seconds since `2001-01-01T00:00:00Z`) to UTC and infers each recording's original local UTC offset (rounded to 15 minutes) from Apple's timestamped filename (`YYYYMMDD HHMMSS-XXXX.m4a`).
5. Removes the temporary snapshot directory in a `finally` block.

## 2. Transcript Extraction (`tsrp.py`)

Apple embeds on-device transcripts directly inside each recording in two container formats:

- **`.m4a` (ISO-BMFF):** Stored inside a `tsrp` box nested under `moov → trak → udta → tsrp` (or `meta`). `_walk_file()` seeks over box headers without reading the large `mdat` audio stream, reading only the tiny `tsrp` payload. Both ISO full-box `meta` (4-byte version/flags header) and QuickTime `meta` (direct `hdlr` child) as well as 64-bit extended box sizes (`size == 1`) and to-EOF boxes (`size == 0`) are supported.
- **`.qta` (QuickTime Audio):** Stored in a QuickTime metadata item keyed `com.apple.VoiceMemos.tsrp`. When no `tsrp` box is found, `extract()` falls back to scanning for JSON opening sentinels (`{"attributedString":` or `{"locale":` — handling either key order) and matches balanced JSON braces while respecting quoted strings and escape sequences.

Two JSON transcript layouts are supported:
- Modern `{"attributedString": {"runs": [...], "attributeTable": [...]}, "locale": {"identifier": "en_US"}}`
- Legacy flat list `{"attributedString": ["some words", {"timeRange": [s, e]}, ...]}` (interpolating word spans proportionally by character length)

Words are grouped into paragraphs (`paragraphs()`) whenever a pause exceeds `1500 ms` or a sentence ends after `120` words.

## 3. Incremental Caching (`export.py` & `store.py`)

Parsing hundreds of recordings on every query would be slow. `Store` keeps an incremental JSON cache in `~/Library/Caches/murmurs` (or `MURMURS_CACHE`):

- Each memo with a transcript is stored at `<cache>/<year>/<id>.json` (atomic temp-file write + `os.replace`, file mode `0600`, directory mode `0700`).
- Each document records a signature: `f"{SCHEMA}:{title}:{st_size}:{st_mtime_ns}"`. Unchanged memos are skipped without opening their audio files.
- Memos without transcripts are recorded by signature in `<cache>/.skipped.json` so they are not re-scanned on subsequent calls unless the file changes (for example, once Apple finishes on-device transcription).

## 4. MCP Server (`mcp_server.py`)

Built on the optional `mcp>=2.3` SDK (`MCPServer`), exposing:
- 5 read-only annotated tools (`library_status`, `list_memos`, `search_memos`, `get_memo`, `get_audio_path`)
- 1 read-only resource (`murmurs://status`)
- 4 reusable prompts (`voice_memos`, `memo_summary`, `memo_search`, `memo_actions`)

Every domain error is converted cleanly to an MCP `ToolError`, keeping the stdio transport resilient.
