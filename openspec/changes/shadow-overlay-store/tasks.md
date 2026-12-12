# Tasks: `shadow-overlay-store`

## 1. Core Overlay Module (`src/murmurs/overlay.py`)

- [ ] 1.1 Implement zero-dependency `OverlayStore` (`sqlite3`, `json`, `os`, `pathlib`) with `PRAGMA application_id = 0x4D55524F`, `PRAGMA user_version = 1`, WAL mode, `overlay_meta` (`overlay_id`, `generation`, `library_scope`, `op_seq`), `overlay_records`, and `overlay_history`.
- [ ] 1.2 Implement containment firewall accepting active `library_root` and `cache_root` (refusing Apple's full Group Container, active library, active cache, symlinks, and unrelated SQLite files across DB open, sidecars, temp files, backup export, and `reset`), plus `0700`/`0600` perms and iCloud Drive WAL warning.
- [ ] 1.3 Implement tag normalization, `speaker_overlay` validation (`user_overlay` / `anonymous_clusters` `^cluster_[0-9]+$`), `transcript_override` + timed JSON validation, size bounds, `expected_revision` optimistic concurrency, no-op suppression, and non-ping-pong consecutive `undo`.
- [ ] 1.4 Implement `list_orphans` against `read_recordings(include_deleted=True)` (distinguishing `recently_deleted` vs `purged_orphan`) and atomic portable JSON `export_bundle` / `import_bundle` (`skip` | `overwrite` | `newer`, optional `--include-history`).

## 2. Unified Store, FTS5 (`INDEX_SCHEMA = "5"`), and Export Merge

- [ ] 2.1 Add explicit `overlay: Path | None = None` to `Store`, bump `INDEX_SCHEMA` `"4"` → `"5"` across `murmurs-index.sqlite` and `murmurs-index-all.sqlite`, and fold `(overlay_id, overlay_generation, row_revision)` into cache validity and `export.signature()` / `.skipped.json`.
- [ ] 2.2 Extend FTS5 and quoted `instr()` search to return memo-level metadata hits (`matched_field`, `at_s: null`) alongside paragraph transcript hits (including `has_transcript=False` memos), and add keyword-only `*, tag: str | None = None` to `Store.list()` and `Store.search()`.
- [ ] 2.3 Wire optional `overlay` into `export.run()` and `cli.show`, keep `"speakers": "not identified"` untouched for `_is_murmurs_export_json`, emit additive `speaker_overlay`, enforce timed vs untimed override rules on `start_s`/`end_s` and SRT/VTT, and fix stale `index.sqlite` doc references (`ROADMAP.md`, `README.md`, `docs/`) to `murmurs-index.sqlite`.

## 3. CLI, Doctor, and Separate `murmurs mcp-overlay` Entrypoint

- [ ] 3.1 Add CLI subcommands: `murmurs annotate`, `murmurs tag`, `murmurs note`, `murmurs overlay {list,history,undo,export,import,reset}` (with `--yes` on `reset`) and `--tag` filter on `list`/`search`.
- [ ] 3.2 Add overlay permission, ownership, and iCloud-Drive WAL checks to `murmurs doctor`.
- [ ] 3.3 Add separate `murmurs mcp-overlay` server entrypoint registering `set_memo_overlay` and `clear_memo_overlay` with exact `recording_id` matching, `clear_fields`, snake_case SDK annotations verified on wire (`readOnlyHint=false`, `destructiveHint=true`, `idempotentHint=false`, `openWorldHint=false`), and untrusted `notes_actor="mcp"` labeling; keep default `murmurs mcp` untouched.

## 4. Synthetic Tests & Quality Gates

- [ ] 4.1 Add synthetic unit and stdio MCP tests (`tests/test_overlay.py`) covering containment refusal (Apple container, active `--library`, `--cache`, symlinks), unrelated DB refusal, `expected_revision` conflicts, consecutive undo, orphan classification, FTS5 + quoted metadata search, `export.run()` invalidation, untimed SRT/VTT refusal, and `mcp-overlay` wire annotations.
- [ ] 4.2 Verify 100.00% statement and branch coverage, zero non-stdlib imports in core, clean `uv run ruff check src tests`, and standalone `python3 -m unittest discover -s tests -v`.
