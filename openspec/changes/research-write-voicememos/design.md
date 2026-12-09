# Design: Architectural Boundaries for Write-Back & Overlay Capabilities

> **Note:** This is a research & architectural boundary design document (`opsx:research` on the `spec-driven` schema). No implementation code is added by this change; this document defines the binding safety firewall for the 5 sibling RFC specifications.

## Context

`murmurs` (`v0.2.0`) is trusted by users and AI coding agents because:
1. Its core (`src/murmurs/` except `mcp_server.py`) is zero-dependency Python 3.10+ stdlib.
2. It opens Apple's `CloudRecordings.db` strictly read-only (`mode=ro` + SQLite Online Backup API snapshot) and never writes inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`.
3. Every default MCP tool declares `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, `openWorldHint=False`.

[`research.md`](./research.md) proves that macOS `VoiceMemos.app` 3.2 provides **no safe headless API** for direct DB writes, in-place transcript editing, renaming, folder moves, or public audio import (`RCImportRecording` is `isDiscoverable: false`).

## Goals / Non-Goals

### Goals
- Codify a permanent architectural firewall preserving `murmurs`'s read-only core invariant.
- Route each viable capability track to its own strictly isolated sibling RFC specification:
  - **Tier 0 (`shadow-overlay-store`)**: Durable local overlay store (`~/.config/murmurs/overlay.sqlite`, outside both Apple's container and `murmurs`'s rebuildable cache).
  - **Tier 1 (`shortcuts-appintents-bridge`)**: Separate companion distribution (`murmurs-shortcuts`) wrapping only official discoverable AppIntents with out-of-band human confirmation and defense-in-depth collision guards.
  - **Exported-Copy Utility (`exported-tsrp-writer`)**: Pure-stdlib `moov/trak/udta/tsrp` writer strictly outside Apple's container with `stco`/`co64` offset recalculation and verified `murmurs.tsrp.extract()` + `words_from_payload()` timing round-trip.
  - **Tier 2 Boundary & Watcher (`catalyst-ui-bridge-and-tracking`)**: Permanent GUI-scripting exclusion from core + read-only `extract.actionsdata` diff watcher + Apple Feedback Assistant draft.

### Non-Goals
- Implementing any write-back code in this research PR.
- Supporting direct `CloudRecordings.db` writes, private `LinkServices` XPC calls, or Accessibility permission requests inside `thoughtpunch/murmurs`.
- Syncing overlay annotations back into Apple's `NSPersistentCloudKitContainer`.

## Architectural Firewall

```text
┌──────────────────────────────────────────────────────────────────────┐
│  Apple Voice Memos Container (STRICTLY READ-ONLY FOR MURMURS)        │
│  ~/Library/Group Containers/group.com.apple.VoiceMemos.shared/       │
│    ├── Recordings/CloudRecordings.db  (SQLite mode=ro + backup)      │
│    └── Recordings/*.m4a, *.qta        (box-seeking read only)        │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ Read-Only Snapshot
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│  murmurs Core (Zero-Dep Stdlib, Read-Only Invariant)                 │
│  library.py · tsrp.py · store.py (FTS5) · export.py · doctor.py      │
│  cli.py · mcp_server.py (readOnlyHint=True on all default tools)     │
└──────────────┬────────────────────────────────────┬──────────────────┘
               │ Explicit opt-in join on ZUNIQUEID  │ Separate distribution
               ▼                                    ▼
┌────────────────────────────────────┐  ┌──────────────────────────────┐
│ TIER 0 (RFC: shadow-overlay-store) │  │ TIER 1 (Separate Package:    │
│ ~/.config/murmurs/overlay.sqlite   │  │ murmurs-shortcuts)           │
│ • Durable (outside cache & Apple)  │  │ • Discoverable AppIntents    │
│ • Separate `murmurs mcp-overlay`   │  │ • Out-of-band human confirm  │
│ • Keeps `"speakers": "not ident."` │  │ • In-Shortcut + Python guard │
│ • Zero Apple container writes      │  └──────────────────────────────┘
└────────────────────────────────────┘
                                        ┌──────────────────────────────┐
                                        │ TIER 3 (PERMANENTLY BANNED)  │
                                        │ ✗ Direct CloudRecordings.db  │
                                        │ ✗ In-place .m4a/.qta edit    │
                                        │ ✗ Private LinkServices XPC   │
                                        └──────────────────────────────┘
```

## Key Cross-Cutting Decisions

1. **Runtime Path Containment Firewall:** Every write utility (`shadow-overlay-store`, `exported-tsrp-writer`) MUST receive the actual active `--library` root and `--cache` root (never rely solely on a hardcoded path or nonexistent env vars) and refuse any destination, temp file, sidecar, or symlink target inside either `~/Library/Group Containers/group.com.apple.VoiceMemos.shared` or the active library root (and for durable overlays, also refuse the rebuildable cache directory).
2. **Speaker Attribution Contract Unchanged:** `"speakers": "not identified"` remains a literal string for Apple's raw transcript so `_is_murmurs_export_json` (`src/murmurs/export.py`) and `AGENTS.md` Rule #4 remain unbroken; user-confirmed speaker overlays live in a separate additive field (`speaker_overlay`).
3. **Out-of-Band Human Confirmation for Native Destructive Actions:** Advisory MCP `ToolAnnotations` and agent-self-servable prepare/confirm tokens do not defend against prompt injection. Native destructive actions (`DeleteRecording`) require verified out-of-band human approval (or remain excluded from MCP altogether); `DeleteFolder` is excluded from v1 because Apple deletes all contained recordings.
4. **Clean Sibling Ownership:**
   - Disposable-account empirical spikes (`S1`, `S1b`, `S2`, `S3`) live in `research-write-voicememos/tasks.md`.
   - The read-only macOS `extract.actionsdata` baseline/watcher and Apple Feedback Assistant draft live in `catalyst-ui-bridge-and-tracking`.

## Open Questions (Resolved by Spikes S1–S3 on Disposable Test Account Only)

1. **Spike S1 (`shortcuts run` headless & sync fidelity):** On a disposable macOS test account with a dedicated test iCloud identity, verify whether `CreateFolder`, `RecordVoiceMemoIntent`, `StopRecording`, and `DeleteRecording` execute without stealing focus (`openAppWhenRun: false`), update `CloudRecordings.db` (`ZEVICTIONDATE`), and sync across devices.
2. **Spike S1b (`RCRecordingEntityStringQuery` matching & folder cascade):** Test identical titles, case/Unicode variants, prefixes, substrings, `DeleteFolder` recording cascade, permission denial, and delayed post-flight Core Data writes—verifying which DB column (`ZENCRYPTEDTITLE`, `ZCUSTOMLABEL`, `ZCUSTOMLABELFORSORTING`) `RCRecordingEntity.name` reflects.
3. **Spike S2 (`File → Import...` metadata preservation):** Import a synthetic `.m4a` containing MP4 `©nam` / `©day` tags via `VoiceMemos.app` `File → Import...` and verify resulting `ZCUSTOMLABEL`, `ZDATE`, automatic on-device `tsrp` generation, and iCloud sync.
4. **Spike S3 (Pre-embedded `tsrp` preservation on import):** Import a synthetic `.m4a` with a valid `moov/trak/udta/tsrp` box (`runs`/`attributeTable`, `[start_s, end_s]`) via `File → Import...` and verify whether `VoiceMemos.app` preserves it or regenerates it.
