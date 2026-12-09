# Spec: Local Shadow Overlay Store (`shadow-overlay`)

## Purpose

Specify a zero-dependency, durable local SQLite overlay store keyed by Apple's `ZUNIQUEID` that supports custom titles, tags, notes, corrected transcripts, and user-confirmed speaker annotations while keeping Apple's Voice Memos container strictly read-only and preserving `murmurs`'s core invariants.

## ADDED Requirements

### Requirement: Isolated Durable Overlay Storage and Ownership Verification
The overlay store SHALL persist annotations in a dedicated local SQLite database outside Apple's Voice Memos container, the active `--library` root, and the active `--cache` root, verifying database ownership before any mutation.

#### Scenario: Overlay refuses paths inside Apple's container, active library, or cache
- **WHEN** a user configures `--overlay` or `MURMURS_OVERLAY_PATH` pointing inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`, the active `--library` directory, or the active `--cache` directory (directly or via symlink)
- **THEN** `OverlayStore` MUST refuse to open, create, export, or reset the file and raise a validation error
- **AND** zero files or SQLite sidecars SHALL be created or modified inside any protected directory.

#### Scenario: Unrelated SQLite file is rejected before mutation or reset
- **WHEN** `--overlay` points to an existing SQLite database whose `PRAGMA application_id` does not equal `0x4D55524F`
- **THEN** `OverlayStore` MUST refuse any write, WAL pragma, or `overlay reset` without modifying the file.

#### Scenario: Hermetic library usage does not silently load global user overlays
- **WHEN** `Store(library=..., cache=...)` is instantiated without an explicit `overlay` path
- **THEN** it MUST NOT read or create `~/.config/murmurs/overlay.sqlite`
- **AND** read-only calls when a configured `overlay` file does not exist MUST NOT create the file on disk.

### Requirement: Non-Destructive Provenance and Unbroken Apple Speaker Contract
Every overlay mutation SHALL preserve Apple's original fields alongside overrides and keep `"speakers": "not identified"` intact for Apple source data.

#### Scenario: Overriding title preserves Apple's original title
- **WHEN** an overlay sets `display_title="Q3 Architecture Review"` on a memo whose Apple title is `"New Recording 42"`
- **THEN** unified reads and exports MUST surface `title="Q3 Architecture Review"`, `apple_title="New Recording 42"`, and `has_overlay=True`.

#### Scenario: Speaker annotations use a separate additive field with strict provenance
- **WHEN** any memo is read or exported (with or without an overlay)
- **THEN** the existing `"speakers"` field MUST remain literal `"not identified"` (preserving `_is_murmurs_export_json` compatibility and `AGENTS.md` Rule #4).
- **WHEN** explicit speaker segments are stored
- **THEN** `speaker_source` MUST be `"user_overlay"` (user-confirmed) or `"anonymous_clusters"` (labels matching `^cluster_[0-9]+$`), every segment MUST satisfy `0 <= start_ms < end_ms`, and reads MUST emit them under the separate `"speaker_overlay"` field.

### Requirement: Optimistic Concurrency, Non-Ping-Pong Undo, and Orphan Distinction
Overlay mutations SHALL enforce `expected_revision` concurrency checks, monotonic revision/generation counters, consecutive undo without oscillation, and orphan classification against `include_deleted=True`.

#### Scenario: Stale expected_revision fails without mutation
- **WHEN** a caller invokes `upsert` with `expected_revision=1` while the current row is at `revision=2`
- **THEN** `OverlayStore` MUST raise `RevisionConflictError` and leave `overlay_records`, `overlay_history`, and `generation` unchanged.

#### Scenario: Consecutive undo steps backward through history cleanly
- **WHEN** a recording is edited twice (`rev 1 -> rev 2 -> rev 3`) and `undo` is invoked twice in succession
- **THEN** the first undo MUST restore the `rev 2` state under a new monotonic `rev 4`
- **AND** the second undo MUST restore the `rev 1` state under `rev 5` rather than re-applying `rev 3`.

#### Scenario: Recently Deleted memos are distinguished from permanently purged orphans
- **WHEN** `list_orphans` inspects overlays against a fresh `read_recordings(include_deleted=True)` snapshot
- **THEN** memos with `deleted_at` populated MUST be classified as `recently_deleted` rather than `purged_orphan`
- **AND** permanently purged memos MUST retain their overlay rows intact.

### Requirement: Unified Cache Invalidation, Search, and Export Projection
Overlay state SHALL invalidate both FTS5 indexes and incremental exports deterministically via `overlay_id` + `generation` + row `revision`, and search SHALL match both metadata and transcript fields.

#### Scenario: Searching matches overlay display title, tags, and notes on metadata-only memos
- **WHEN** an overlay adds `display_title="Board Prep"` and `tags=["finance"]` to a memo with `has_transcript=False`
- **THEN** `Store.search("Board Prep")` (both unquoted and quoted `"Board Prep"`) MUST return a memo-level hit with `matched_field="title"` and `at_s=None`
- **AND** `Store.list(tag="finance")` (using keyword-only `tag`) MUST return that memo.

#### Scenario: Overlay edits invalidate both FTS5 cache and `export.run()` manifests
- **WHEN** a user updates `notes_markdown` on a memo that was previously exported via `export.run()`
- **THEN** the next `Store` refresh (using `INDEX_SCHEMA="5"`) and the next `export.run()` MUST detect the changed overlay `(overlay_id, row_revision)` and refresh both `murmurs-index.sqlite` and the exported artifact.

#### Scenario: Untimed transcript overrides do not fabricate subtitle timestamps
- **WHEN** a memo has a plain untimed `transcript_override` without `transcript_timed_json`
- **THEN** `get_memo(start_s=..., end_s=...)` MUST reject untimed slicing unless `source="apple"` is explicitly requested
- **AND** SRT/VTT rendering MUST NOT fabricate fake word timestamps from untimed text.

### Requirement: Separate Destructive MCP Entrypoint and Input Bounds
Default `murmurs mcp` SHALL remain strictly read-only; overlay write tools SHALL live only in `murmurs mcp-overlay` with exact ID matching, destructive annotations, and untrusted-actor tagging.

#### Scenario: Default MCP server exposes zero overlay write tools
- **WHEN** `murmurs mcp` starts
- **THEN** `set_memo_overlay` and `clear_memo_overlay` MUST NOT be registered
- **AND** every default tool MUST retain `readOnlyHint=True`.

#### Scenario: `murmurs mcp-overlay` enforces exact IDs, bounds, and destructive annotations
- **WHEN** `murmurs mcp-overlay` advertises `set_memo_overlay` and `clear_memo_overlay`
- **THEN** both tools MUST expose camelCase wire annotations `readOnlyHint=false`, `destructiveHint=true`, `idempotentHint=false`, `openWorldHint=false`
- **AND** passing a title or partial ID prefix (instead of an exact normalized `recording_id`) or exceeding size caps MUST fail without modifying `overlay.sqlite`
- **AND** notes written via MCP MUST be recorded with `notes_actor="mcp"` and labeled as untrusted data when read back.
