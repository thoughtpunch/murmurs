# Proposal: `shadow-overlay-store` — Local Shadow Overlay Store Keyed by `ZUNIQUEID`

> **Change type:** Feature RFC specification (Tier 0 from `research-write-voicememos`, using the `spec-driven` OpenSpec schema)
> **Status:** Request for Comments (Draft RFC — zero production code changed yet)
> **Owner:** `thoughtpunch/murmurs`

## Why

Empirical research on macOS `VoiceMemos.app` 3.2 (`research-write-voicememos`) confirmed that Apple provides no safe, headless API to rename memos, organize multi-tag views, attach summaries/notes, correct proper-noun typos in transcripts, or record user-confirmed speaker annotations inside `CloudRecordings.db`—and direct SQLite or in-place audio mutation risks `NSPersistentCloudKitContainer` iCloud corruption.

Yet ~90% of real user and AI-agent "edit a Voice Memo" workflows do **not** require mutating Apple's database at all. They want durable, searchable, exportable local annotations keyed to Apple's `ZUNIQUEID`.

## Prior Art & Reuse Evaluation

- **Existing `murmurs` modules (`src/murmurs/store.py`, `export.py`, `library.py`, `doctor.py`, `cli.py`, `mcp_server.py`):** Reuse `store.py`'s `PRAGMA application_id` ownership verification, `_open_private_sqlite` (`0700`/`0600`) pattern, `export._check_non_overlapping` containment checks, and `INDEX_SCHEMA` migration mechanism (bumping `INDEX_SCHEMA` `"4"` → `"5"` across both `murmurs-index.sqlite` and `murmurs-index-all.sqlite`).
- **External local-first prior art (Obsidian frontmatter sidecars, `osxphotos` export manifests):** Confirms that keeping user-owned annotations strictly decoupled from Apple's private Core Data container avoids iCloud sync conflicts while enabling deterministic Git/Obsidian portability.

## What Changes

Introduce a **zero-dependency, strictly local Shadow Overlay Store** (`src/murmurs/overlay.py`) keyed by lowercased Apple `ZUNIQUEID` (`recording_id`), isolated from both Apple's Voice Memos container and `murmurs`'s rebuildable cache directory:

1. **Dedicated Durable Overlay Database (`~/.config/murmurs/overlay.sqlite`, mode `0600` in `0700` dir)** with `PRAGMA application_id` ownership check, WAL mode, explicit library-scope binding, monotonic `generation` counter in `overlay_meta`, optimistic concurrency (`expected_revision`), and monotonic append-only undo history (`overlay_history`).
2. **Non-Destructive Metadata, Transcript & Speaker Overlay Provenance:**
   - `display_title` (preserves `apple_title`)
   - `tags` (normalized lowercase sorted list, multi-tag support)
   - `virtual_folder` (preserves `apple_folder`)
   - `notes_markdown` (user/agent notes tagged with `actor` provenance)
   - `transcript_override` + `transcript_source` (`"user_edit"` | `"external_asr"`) + explicit timed vs untimed semantics (always preserves raw Apple `tsrp` text)
   - **Speaker contract preserved:** Existing `"speakers"` field stays literal `"not identified"` for Apple source data (preserving `AGENTS.md` Rule #4 and `_is_murmurs_export_json` in `src/murmurs/export.py`). Explicit user-confirmed speaker annotations live in a separate additive `speaker_overlay` field (`source: "user_overlay"` or anonymous diarizer clusters `cluster_0`, never guessed human names).
3. **Unified Read-Side Projection Across `Store`, FTS5, `cli.show`, and `export.run`:**
   - Explicit `Store(..., overlay: Path | None = None)` parameter (zero silent `~/.config/murmurs` auto-loading in tests!).
   - Bumps `INDEX_SCHEMA` `"4"` → `"5"`, folds `(overlay_id, overlay_generation, row_revision)` into cache and export signatures (`export.signature` / `.skipped.json`), adds memo-level metadata search hits (`matched_field`, `at_s: null`) alongside paragraph transcript hits, and adds keyword-only `tag` filter to `Store.list()` and `Store.search()`.
4. **CLI & Portable Backup/Sync:**
   - `murmurs annotate`, `murmurs tag`, `murmurs note`, `murmurs overlay {list,history,undo,export,import,reset}`.
5. **Strict MCP Isolation (`murmurs mcp-overlay`):**
   - Default `murmurs mcp` remains **100% read-only** (`readOnlyHint=True`).
   - Overlay write tools (`set_memo_overlay`, `clear_memo_overlay`) live in a separate explicit entrypoint `murmurs mcp-overlay`, require exact normalized `recording_id`, distinguish omitted fields from explicit `clear_fields`, declare `read_only_hint=False`, `destructive_hint=True`, `idempotent_hint=False`, `open_world_hint=False`, and label agent-authored notes as untrusted in read-only prompts.

## Capabilities

### New Capabilities

- `shadow-overlay`: Zero-dependency durable local SQLite overlay store, ownership/containment firewall, revisioned undo history, unified `Store`/FTS5/`export.run` merge, portable JSON export/import, CLI commands, and separate `murmurs mcp-overlay` server entrypoint.

### Modified Capabilities

- None to Apple's library (strictly read-only invariant preserved). `Store`, `export.run`, `cli`, `doctor`, and `mcp_server` gain additive, backward-compatible overlay hooks.

## Impact

- **Apple container writes:** Zero.
- **Core dependencies:** Zero (Python 3.10+ stdlib only).
- **ROADMAP.md non-goals:** Fully compliant (zero writes to Apple's library, zero cloud uploads, zero fabricated speaker diarization).
- **Test coverage:** 100% statement and branch coverage using synthetic libraries and isolated temp `MURMURS_OVERLAY_PATH`.

## Out of Scope

- Writing overlay edits back into Apple's `CloudRecordings.db` or `.m4a`/`.qta` files inside Apple's container.
- Fabricating human speaker names from raw `tsrp` text or unconfirmed diarizer output.
- Network sync services or cloud hosting of overlay data.
