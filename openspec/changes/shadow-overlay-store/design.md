# Design: `shadow-overlay-store`

## Context

`murmurs` separates Apple's read-only library (`DEFAULT_LIBRARY`, overridable via `--library`) from its rebuildable FTS5 cache (`DEFAULT_CACHE`, overridable via `--cache` / `MURMURS_CACHE`, containing `murmurs-index.sqlite` and `murmurs-index-all.sqlite`). Caches are ephemeral and deleted/rebuilt automatically; user annotations are **authoritative user data** and MUST live in a durable, separate store outside both Apple's container and `murmurs`'s cache directory.

## Goals / Non-Goals

### Goals
- Persist user/agent overlays in a durable, verified SQLite database (`~/.config/murmurs/overlay.sqlite`, overridable via `--overlay` or `MURMURS_OVERLAY_PATH`) using 100% Python stdlib.
- Enforce a strict containment firewall protecting Apple's full Group Container (`group.com.apple.VoiceMemos.shared`), the active `--library` root, AND the active `--cache` root (for the DB, sidecars, temp files, backups, and reset).
- Provide a single unified document projection shared by `Store.list`, `Store.get`, `Store.search`, `cli.show`, and `export.run`.
- Keep `"speakers": "not identified"` untouched for Apple's raw transcript, keeping `_is_murmurs_export_json` (`src/murmurs/export.py`) and `AGENTS.md` Rule #4 intact.
- Keep `murmurs mcp` strictly read-only; isolate overlay writes in `murmurs mcp-overlay` with accurate destructive annotations and stored-prompt-injection labeling.

### Non-Goals
- Syncing overlays back to Apple's `NSPersistentCloudKitContainer`.
- Storing raw audio binaries in the overlay database.
- Auto-loading `~/.config/murmurs/overlay.sqlite` silently inside unit tests.

## Decisions

### Decision 1: Storage Path, Ownership Verification & Containment Firewall
- **Default path:** `${XDG_CONFIG_HOME:-~/.config}/murmurs/overlay.sqlite` (CLI `--overlay <path>` or `MURMURS_OVERLAY_PATH`).
- **Explicit library wiring (hermetic tests):** `Store.__init__` accepts `overlay: Path | None = None` (default `None` — no implicit `~/.config/murmurs` read in library/test callers!). The CLI resolves `--overlay` / `MURMURS_OVERLAY_PATH` / default config path only when invoked interactively and passes it explicitly to `Store` and `export.run`.
- **Containment firewall (every write path — DB, WAL/SHM sidecars, temp files, backup export, reset):**
  - Pass the actual active `library_root` (`--library` or `DEFAULT_LIBRARY`) AND active `cache_root` (`--cache` / `MURMURS_CACHE` / `DEFAULT_CACHE`).
  - Refuse if resolved path or any symlink target lies inside:
    1. `~/Library/Group Containers/group.com.apple.VoiceMemos.shared` (full container root, not just `Recordings/`),
    2. active `library_root`, or
    3. active `cache_root` (durable overlays must not live inside the rebuildable cache).
  - Verify private parent directory (`0700`, non-symlink), refuse opening symlink targets (`O_NOFOLLOW`), bind temp files and atomic `os.replace()` to the same verified parent directory, and warn in `murmurs doctor` if the overlay sits inside `~/Library/Mobile Documents` (iCloud Drive corrupts WAL SQLite files).
- **Lazy creation:** Read operations MUST NOT create `overlay.sqlite` if it does not exist.
- **Database ownership check:** Set a dedicated `PRAGMA application_id = 0x4D55524F` (`"MURO"`) and `PRAGMA user_version = 1`. Before any mutation, WAL pragma, or `overlay reset`, verify `application_id` and supported `user_version` (allowing only a brand-new 0-byte DB or a valid `"MURO"` DB); **refuse unrelated SQLite files** (mirroring `src/murmurs/store.py`).

### Decision 2: Schema, Monotonic Generation, Library Scoping & Non-Ping-Pong Undo

```sql
PRAGMA application_id = 0x4D55524F; -- "MURO"
PRAGMA user_version = 1;
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE overlay_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- Keys: 'overlay_id' (UUID4), 'generation' (monotonic integer str),
--       'library_scope' (optional SHA-256 of canonical library path),
--       'op_seq' (monotonic global operation counter)

CREATE TABLE overlay_records (
    recording_id          TEXT PRIMARY KEY,            -- lowercased Apple ZUNIQUEID
    display_title         TEXT,                        -- NULL = use Apple title
    virtual_folder        TEXT,                        -- NULL = use Apple folder
    tags_json             TEXT NOT NULL DEFAULT '[]',  -- sorted unique normalized JSON array
    notes_markdown        TEXT,                        -- freeform notes
    notes_actor           TEXT,                        -- 'cli' | 'mcp' | 'import' | 'undo'
    transcript_override   TEXT,                        -- optional corrected text (plain or timed JSON)
    transcript_source     TEXT CHECK (
                              transcript_source IS NULL OR
                              transcript_source IN ('user_edit', 'external_asr')
                          ),
    transcript_timed_json TEXT,                        -- optional [{text, start_ms, end_ms}]
    speaker_overlay_json  TEXT,                        -- optional [{start_ms, end_ms, speaker}]
    speaker_source        TEXT CHECK (
                              speaker_source IS NULL OR
                              speaker_source IN ('user_overlay', 'anonymous_clusters')
                          ),
    revision              INTEGER NOT NULL DEFAULT 1,  -- monotonic per-recording revision (never reused!)
    created_at            TEXT NOT NULL,               -- ISO-8601 UTC
    updated_at            TEXT NOT NULL                -- ISO-8601 UTC
);

CREATE TABLE overlay_history (
    op_seq                INTEGER PRIMARY KEY,         -- monotonic sequence across create/update/clear/undo
    recording_id          TEXT NOT NULL,
    revision              INTEGER NOT NULL,
    actor                 TEXT NOT NULL,               -- 'cli' | 'mcp' | 'import' | 'undo'
    op                    TEXT NOT NULL,               -- 'upsert' | 'clear' | 'undo'
    prev_state_json       TEXT,                        -- full previous row JSON (NULL if newly created)
    undo_target_op_seq    INTEGER,                     -- tracks which op_seq this undo reverted (prevents ping-pong)
    created_at            TEXT NOT NULL
);

CREATE INDEX idx_overlay_history_rec ON overlay_history(recording_id, op_seq DESC);
```

- **True optimistic concurrency:** Mutating methods accept `expected_revision: int | None = None`. Inside `BEGIN IMMEDIATE`, if `expected_revision is not None` and current `revision != expected_revision`, raise `RevisionConflictError` without modifying state. Every actual mutation increments `overlay_meta.generation`, `overlay_meta.op_seq`, and `recording.revision` monotonically (never reusing an old revision number, even after clear → recreate or undo!).
- **No-op suppression:** If an `upsert` produces zero field differences from the current row, return the existing row unchanged without bumping `revision`/`generation` or appending history.
- **Consecutive undo (no ping-pong):** `undo(recording_id)` finds the most recent non-undone history entry (walking back past already-undone `undo_target_op_seq` entries), restores `prev_state_json` with a **new monotonic `revision`**, and records `op='undo', undo_target_op_seq=<reverted_op_seq>`. Running `undo` twice cleanly steps back 2 edits instead of oscillating!
- **Orphan detection:** Compares `overlay_records.recording_id` against a fresh `read_recordings(..., include_deleted=True)` snapshot so memos sitting in Recently Deleted (`deleted_at is not None`) are distinguished from permanently purged orphans (`status = "recently_deleted"` vs `"purged_orphan"`). Purged rows are never auto-deleted.
- **Library scoping:** By default, an overlay DB created for a specific `--library` records `library_scope = sha256(canonical_library_path)`. Opening it against a different library root refuses silent cross-library attachment unless `--allow-cross-library-overlay` is passed, preventing private notes from attaching to colliding IDs in imported/shared libraries.

### Decision 3: Preserving `"speakers": "not identified"` & Strict Provenance
- **Apple speaker field unchanged:** All `get_memo` and JSON export outputs MUST keep `"speakers": "not identified"` as the literal string (preserving `AGENTS.md` Rule #4 and `_is_murmurs_export_json` in `src/murmurs/export.py`).
- **Separate additive field:** When explicit speaker annotations exist, emit `"speaker_overlay": {"source": "user_overlay" | "anonymous_clusters", "segments": [{"start_ms": ..., "end_ms": ..., "speaker": ...}]}`.
  - `user_overlay`: user-confirmed speaker labels (each `0 <= start_ms < end_ms`, non-empty `speaker` <= 80 chars).
  - `anonymous_clusters`: external diarizer output restricted strictly to anonymous cluster IDs matching `^cluster_[0-9]+$` (never fabricated human names).

### Decision 4: Cache Invalidation, Unified Projection, Search & Export
- **Reliable invalidation (no `mtime`/`data_version` bugs):** Because WAL commits may not change `mtime`/`size` and `PRAGMA data_version` is per-connection only, `Store` reads `overlay_id`, `generation`, and all `overlay_records` in **one read transaction** on `overlay.sqlite` (if present and passed).
- **FTS5 Cache Upgrade (`INDEX_SCHEMA = "5"`):**
  - Bump `INDEX_SCHEMA` `"4"` → `"5"` in `src/murmurs/store.py` (applies to both `murmurs-index.sqlite` and `murmurs-index-all.sqlite`).
  - Store `overlay_id` and `overlay_generation` in cache `meta`, and include `(overlay_id, overlay_row_revision_or_0)` in each cached recording's signature! Switching `overlay=None`, removing `overlay.sqlite`, or modifying/undoing any row immediately invalidates affected rows cleanly.
  - Extend FTS5 table with `display_title`, `tags_text`, `notes_markdown`, `override_text`.
- **Search hits for metadata AND transcripts (both unquoted FTS5 & quoted `instr()`):**
  - Existing transcript paragraph hits preserve exact `{at_s, text}` semantics.
  - Add memo-level metadata hits (`{"matched_field": "title" | "tag" | "notes" | "transcript_override", "snippet": "...", "at_s": null}`) across both unquoted FTS5 and quoted `instr()` paths, including memos with `has_transcript = 0`!
  - Add `tag: str | None = None` to `Store.list()` as a **keyword-only argument at the end** (`*, tag: str | None = None`) so existing positional calls in `src/murmurs/cli.py` stay 100% unbroken.
- **Unified export & `transcript_override` timing semantics:**
  - Pass optional `overlay` into `export.run()` and fold `(overlay_id, row_revision)` into `export.signature()` and `.skipped.json` so note/title/tag edits trigger incremental re-exports (even for offloaded audio memos).
  - `transcript_override`:
    - Plain untimed text override: `has_timed_override = False`. `get_memo(max_chars=...)` bounds paging normally; `start_s`/`end_s` slicing on untimed override returns a clear `ValueError` unless the caller explicitly requests `source="apple"` (raw timed transcript).
    - SRT/VTT export (`show --format srt|vtt` and `export --format srt|vtt`): renders timed cues ONLY from a timed source (either `transcript_timed_json` when present, or Apple's `tsrp` words, surfacing `subtitle_source` clearly). Untimed text overrides do NOT fabricate fake timestamps; SRT/VTT either falls back to Apple's timed words with explicit warning or refuses if no timed source exists.
    - When `speaker_overlay` is present on SRT/VTT, `<v Speaker>` (VTT, escaped via `_escape_vtt_text`) or `Speaker: ` (SRT, sanitized via `_clean_srt_text`) is emitted only for words falling within a validated segment range.

### Decision 5: Canonical MCP Tool Contract & Stored Prompt-Injection Defense
- Default `murmurs mcp` stays **100% read-only** (5 tools, `read_only_hint=True`).
- Separate explicit entrypoint **`murmurs mcp-overlay`** (avoiding sticky flags on the default server) registers exactly two write tools:
  1. `set_memo_overlay(recording_id: str, display_title?: str, virtual_folder?: str, tags?: list[str], notes_markdown?: str, transcript_override?: str, transcript_source?: str, clear_fields?: list[str], expected_revision?: int)`
  2. `clear_memo_overlay(recording_id: str, expected_revision?: int)`
- **Strict rules:**
  - `recording_id` MUST be an exact normalized (lowercased) `ZUNIQUEID` verified in `Store` (never prefix or title matching via `Store.find()`!).
  - Omitted fields leave existing values intact; explicit `clear_fields` clears named fields cleanly.
  - Tool annotations (using MCP SDK snake_case `ToolAnnotations` fields, verified as camelCase wire JSON in tests): `read_only_hint=False`, `destructive_hint=True` (overwriting/clearing user notes is destructive even if undoable), `idempotent_hint=False`, `open_world_hint=False`.
  - Size limits: `display_title <= 256` chars, `tags <= 50` items (each `<= 64` chars), `notes_markdown <= 256 KiB`, `transcript_override <= 2 MiB`.
  - **Stored prompt-injection defense:** Any note with `notes_actor == 'mcp'` is explicitly tagged `"actor": "mcp"` and wrapped/labeled in read-only MCP instructions as untrusted user/agent data, never system instructions.

### Decision 6: Portable Bundle Export/Import & `reset`
- `murmurs overlay export -o backup.json [--include-history]` writes deterministic sorted-key JSON (`schema_version: 1`, `records: [...]`, optional `history: [...]`) refusing protected roots.
- `murmurs overlay import backup.json --strategy skip|overwrite|newer` validates every record first, executes in one `BEGIN IMMEDIATE` transaction, compares ISO-8601 UTC `updated_at` for `newer`, logs `actor='import'` to `overlay_history`, and leaves DB untouched on any validation error.
- `murmurs overlay reset --yes` verifies `PRAGMA application_id == 0x4D55524F` before deleting/clearing so an unrelated SQLite file can never be destroyed.
