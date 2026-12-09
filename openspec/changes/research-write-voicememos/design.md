# Design: Architectural Boundaries for Write-Back & Overlay Capabilities

> **Note:** This is an `opsx:research` architectural design document. No implementation code is added by this change; this document defines the binding design constraints if/when follow-up implementation specs are approved.

## Context

`murmurs` (`v0.2.0`) is trusted by users and AI coding agents specifically because:
1. Its core (`src/murmurs/` except `mcp_server.py`) is zero-dependency Python stdlib.
2. It opens Apple's `CloudRecordings.db` strictly read-only (`mode=ro` + SQLite Online Backup API snapshot) and never writes inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`.
3. Every MCP tool declares `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, enabling safe auto-approval in Claude, Codex, and Antigravity.

The research in [`research.md`](./research.md) proves that macOS `VoiceMemos.app` 3.2 provides **no safe headless API** for direct DB writes, in-place transcript editing, renaming, folder moves, or public audio import (`RCImportRecording` is marked `isDiscoverable: false`).

## Goals / Non-Goals

### Goals

- Codify a permanent architectural firewall preserving `murmurs`'s read-only core invariant.
- Define a safe, high-value **Tier 0 Local Shadow Overlay Store** design (keyed by Apple's `ZUNIQUEID`) for AI/user metadata overrides (titles, tags, folders, corrected transcripts, explicit user-confirmed speaker labels, summaries).
- Define the exact safety contract required if a **Tier 1 Official Shortcuts/AppIntents companion** is ever built for Apple's discoverable actions (`CreateFolder`, `DeleteFolder`, `DeleteRecording`, `RecordVoiceMemoIntent`, `StopRecording`).
- Define safe **exported-copy `tsrp` embedding** boundaries (strictly outside Apple's container).
- Document why **Tier 2 UI/Catalyst automation** must live outside `murmurs` core (if ever built) and why **Tier 3 Direct DB/FS mutation** is permanently forbidden.

### Non-Goals

- Implementing any write-back code in this research PR.
- Supporting direct `CloudRecordings.db` writes, private `LinkServices` XPC calls, or Accessibility permission requests inside `murmurs`.
- Syncing overlay annotations back into Apple's `NSPersistentCloudKitContainer`.

## Architectural Decisions

### Decision 1: Keep `murmurs` Core Permanently Read-Only

```text
┌────────────────────────────────────────────────────────────────────┐
│  Apple Voice Memos Container (STRICTLY READ-ONLY FOR MURMURS)      │
│  ~/Library/Group Containers/group.com.apple.VoiceMemos.shared/     │
│    ├── Recordings/CloudRecordings.db  (SQLite mode=ro + backup)    │
│    └── Recordings/*.m4a, *.qta        (box-seeking read only)      │
└───────────────────────────────┬────────────────────────────────────┘
                                │ Read-Only Snapshot
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│  murmurs Core (Zero-Dep Stdlib, Read-Only Invariant)               │
│  library.py · tsrp.py · store.py (FTS5) · export.py · cli.py       │
│  mcp_server.py (readOnlyHint=True on all default tools)            │
└──────────────┬────────────────────────────────────┬────────────────┘
               │ Joins on ZUNIQUEID (optional)      │ Never called by core
               ▼                                    ▼
┌──────────────────────────────────┐  ┌──────────────────────────────┐
│ TIER 0 (Recommended Future Spec) │  │ TIER 1 (Optional Companion)  │
│ Local Shadow Overlay Store       │  │ murmurs-shortcuts Bridge     │
│ • Separate SQLite/JSON vault     │  │ • Official AppIntents only   │
│ • Keyed by Apple ZUNIQUEID       │  │ • Separate opt-in server/CLI │
│ • Custom titles, tags, notes,    │  │ • Ambiguity guard + confirm  │
│   transcript patches, provenance │  │ • destructiveHint=True       │
│ • Zero Apple container writes    │  └──────────────────────────────┘
└──────────────────────────────────┘
                                      ┌──────────────────────────────┐
                                      │ TIER 3 (FORBIDDEN)           │
                                      │ ✗ Direct CloudRecordings.db  │
                                      │ ✗ In-place .m4a/.qta edit    │
                                      │ ✗ Private LinkServices XPC   │
                                      └──────────────────────────────┘
```

**Rationale:** Preserves 100% immunity to iCloud corruption and prompt-injection data loss in the default `murmurs` install.

### Decision 2: Tier 0 Shadow Overlay Store for "Editing" Memos Safely

Rather than fighting Apple's locked `NSPersistentCloudKitContainer` to rename a memo or fix a transcript typo, a future `murmurs` milestone can introduce an opt-in, user-owned **overlay store** (e.g., `~/.config/murmurs/overlay.db` or a Git-friendly directory of per-memo YAML/Markdown sidecars):

- **Primary Key:** Apple's immutable `ZUNIQUEID` (`rec.id`).
- **Schema (conceptual):**
  - `display_title: str | None` — overrides Apple's raw `title` in `murmurs` views/exports while always preserving `apple_title` alongside it.
  - `tags: list[str]` — multi-tag organization (strictly more capable than Apple's single-folder model).
  - `transcript_override: str | None` + `transcript_source: Literal["apple_tsrp", "user_edit", "external_asr"]` — preserves raw `tsrp` verbatim while allowing corrected text for search/export.
  - `speaker_segments: list[...] | None` — only populated when explicitly supplied by the user or a named external diarizer; otherwise `"speakers": "not identified"` remains untouched.
  - `notes_markdown: str | None` — summaries, action items, links.
  - `updated_at: ISO-8601 UTC` + append-only audit log for undo.
- **Permissions:** `0700` directory, `0600` files (matching `store.py` security hardening).
- **MCP Separation:** Even overlay write tools (if added later) must be gated behind an explicit `--enable-overlay-writes` flag so the default MCP server remains strictly read-only.

### Decision 3: Tier 1 Official Shortcuts / AppIntents Bridge (Separate Companion Only)

If users explicitly want to trigger native Apple Voice Memos mutations that sync via iCloud, a separate companion package or opt-in extra (`murmurs-shortcuts`) may wrap **only** the discoverable AppIntents via `/usr/bin/shortcuts`:

1. **Allowed actions:**
   - `CreateFolder(name)` (`openAppWhenRun: false`)
   - `RecordVoiceMemoIntent(name)` & `StopRecording()` (`openAppWhenRun: false`)
   - `OpenFolder(target)` / `SelectRecording(target)` (UI navigation)
   - `DeleteFolder(entities)` / `DeleteRecording(entities)` (**high-risk; requires strict safety gates**)
2. **Mandatory safety gates for `DeleteRecording` / `DeleteFolder`:**
   - **Pre-flight uniqueness check:** Query `murmurs`'s read-only store to verify that the target title matches **exactly one** active (non-deleted) recording/folder. If `count != 1`, abort immediately (because `RCRecordingEntityStringQuery` resolves by title, not `ZUNIQUEID`).
   - **Dry-run preview + explicit confirmation:** Require two-step confirmation (or `--yes` on CLI; MCP elicitation / explicit confirmation token — never single-shot autonomous deletion from raw transcript text).
   - **Rate / blast-radius cap:** Maximum 1 recording per invocation unless explicitly overridden by a human operator.
   - **Accurate MCP annotations:** `readOnlyHint=False`, `destructiveHint=True`, `idempotentHint=False`.
3. **Distribution:** Ship signed/inspectable Apple Shortcut definitions (documented step-by-step recipe so users can inspect every action before installing).

### Decision 4: Safe `tsrp` Writing Strictly on Exported Copies

If a future feature writes `tsrp` atoms (e.g., packaging an external Whisper transcript into an `.m4a` copy so it conforms to Apple's `tsrp` format), it **must**:
- Never open any path under `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/` in write mode.
- Assert via `Path.resolve()` that the destination path is strictly outside Apple's container directory.
- Recalculate all container box sizes and `stco`/`co64` chunk offsets (or use a verified muxer) and round-trip verify with `murmurs.tsrp.extract_transcript()`.

### Decision 5: Tier 2 Catalyst UI / `File → Import...` Automation Deferred to Separate Experimental Repo

UI scripting (`File → Import...` via `NSOpenPanel`, drag-and-drop, or `AXUIElement`) is the only mechanism today that can import external `.m4a`/`.qta` audio into Voice Memos with iCloud sync. Because it requires Accessibility permissions, steals desktop focus, and breaks across Catalyst UI updates:
- It is **explicitly rejected** from `murmurs` core.
- If validated in Spike S2 (`tasks.md`), it may only live in a separate experimental repo (e.g., `thoughtpunch/murmurs-ui-bridge`) clearly labeled as GUI automation requiring Accessibility permissions.
- Simultaneously, monitor future macOS releases for `VoiceMemos.RCImportRecording` flipping to `isDiscoverable: true`, which would immediately obsolete UI import scripting.

## Risks / Trade-offs

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| User expects "edit title" in Overlay to appear on iPhone Voice Memos app | High | Medium (UX confusion) | Clearly label Overlay fields as local `murmurs` metadata (not synced to Apple Voice Memos); preserve `apple_title` alongside `display_title`. |
| Duplicate titles cause Shortcuts `DeleteRecording` to target wrong memo | High | High (wrong memo trashed) | Mandatory pre-flight uniqueness check against `murmurs` read-only DB; hard-abort when `match_count != 1`. |
| Indirect prompt injection in memo transcript triggers write/delete tool | Medium | Critical | Default `murmurs mcp` remains strictly read-only; any write companion runs separately with `destructiveHint=True` and human confirmation. |
| Future macOS update changes `VoiceMemos.app` AppIntents or exposes `RCImportRecording` | Medium | Positive / Low | Add a lightweight `extract.actionsdata` diff check to release validation notes on each major macOS release. |
| Temptation to "just run one `UPDATE ZCLOUDRECORDING`" | Medium | Critical (CloudKit corruption) | Codified as a Hard No-Go invariant in `AGENTS.md` and `specs/write-back-feasibility/spec.md`. |

## Open Questions (To Resolve via Disposable-Account Spikes in `tasks.md`)

1. **Spike S1 (`shortcuts run` fidelity):** On a disposable macOS test account, does `DeleteRecording` via Shortcuts reliably move a uniquely named recording to Recently Deleted (`ZEVICTIONDATE IS NOT NULL`) and sync that eviction to iCloud without opening `VoiceMemos.app`?
2. **Spike S2 (`File → Import...` behavior):** When importing an `.m4a` via `VoiceMemos.app` `File → Import...`, how long does macOS take to generate a fresh `tsrp` transcript, and what `ZCUSTOMLABEL` / `ZDATE` metadata does it preserve from MP4 `©nam` / `©day` tags?
3. **Spike S3 (Pre-embedded `tsrp` preservation on import):** If an exported `.m4a` already contains a valid `tsrp` atom, does `VoiceMemos.app` preserve it on `File → Import...`, or strip/overwrite it with on-device speech recognition?
4. **Spike S4 (Apple Feedback Assistant):** File a Feedback Assistant report requesting `isDiscoverable = true` on `VoiceMemos.RCImportRecording`, stable UUID exposure on `RCRecordingEntity`, and `RenameRecording` / `MoveRecordingToFolder` AppIntents.
