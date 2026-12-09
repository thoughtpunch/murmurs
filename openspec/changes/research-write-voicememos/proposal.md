# Proposal: `opsx:research` — Writing, Creating, and Editing Apple Voice Memos Back into the Ecosystem

> **Change type:** `opsx:research` (Research, feasibility analysis, and architectural decision specification — **zero production write code in `murmurs` core**)
> **Status:** Draft Research Proposal (for review & Go/No-Go decision)
> **Owner:** `thoughtpunch/murmurs`

## Why

`murmurs` (`v0.2.0`) solves the **read, search, and export** side of Apple Voice Memos cleanly: read-only SQLite Online Backup snapshots (`mode=ro`), zero-dependency `.m4a` (`tsrp`) and `.qta` (`meta → keys + ilst → data`) transcript extraction, local FTS5 indexing, and `.md`/`.srt`/`.vtt`/`.json` export.

Once agents and power users can read memos reliably, the immediate follow-up question is:

> **What would it take to write, create, import, rename, organize, edit transcripts, or delete Voice Memos *back* into Apple's Voice Memos ecosystem (macOS + iCloud sync to iOS/iPadOS/watchOS)?**

Because Apple Voice Memos is a closed, Mac Catalyst, `NSPersistentCloudKitContainer`-backed system app with **no AppleScript dictionary, no URL scheme, and no public document import handler**, naive write approaches (like editing `CloudRecordings.db` directly or dropping `.m4a` files into `group.com.apple.VoiceMemos.shared/Recordings/`) risk **iCloud sync conflicts, silent overwrites, or permanent Core Data database corruption**.

Before writing a single line of mutating code—or risking `murmurs`'s core read-only trust contract (which enables zero-friction `readOnlyHint=True` MCP auto-approval)—we need a rigorous, primary-source technical investigation and a formal architectural boundary specification.

## What Changes

This `opsx:research` change introduces **no runtime code changes** to `src/murmurs/`. It adds a complete OpenSpec research package under `openspec/changes/research-write-voicememos/`:

1. **[`research.md`](./research.md)** — Primary-source technical investigation of `VoiceMemos.app` 3.2 (build 1380, macOS 26.7.3) covering:
   - Full inventory of all **14 AppIntents** (`10` discoverable via Shortcuts vs `4` hidden/internal, including the key discovery of Apple's non-discoverable `RCImportRecording` and `RCCombineRecordings` intents).
   - Verification of absent automation surfaces (`CFBundleURLTypes = None`, `CFBundleDocumentTypes = None`, no `.sdef` / AppleScript support).
   - Deep failure-mode analysis of direct `CloudRecordings.db` SQLite writes (`NSPersistentCloudKitContainer`, `Z_PRIMARYKEY`, `ACHANGE`/`ATRANSACTION` persistent history, `ANSCKRECORDMETADATA`, `ZENCODEDRECORD`, WAL races) and in-place `.m4a`/`.qta` `tsrp` mutation (`CKAsset` integrity).
   - Assessment of Catalyst UI / `File → Import...` / drag-and-drop / Accessibility (`AXUIElement`) automation.
   - Complete **Capability × Mechanism Feasibility Matrix** and **TCC / Prompt-Injection Security Threat Model**.
2. **[`design.md`](./design.md)** — Concrete architectural decision options and recommended split:
   - **Invariant:** `murmurs` core remains **100% read-only**.
   - **Recommended Option A (High ROI, Zero Apple Risk):** Local **Shadow Overlay Store** keyed by Apple's stable `ZUNIQUEID` for AI-edited titles, tags, speaker labels, summaries, and corrected transcripts—plus safe `tsrp` rewriting on **exported** `.m4a` copies only.
   - **Recommended Option B (Narrow Safe Native Actions):** Separate opt-in **Shortcuts/AppIntents companion** (`murmurs-shortcuts` or isolated extra) exposing only Apple's official discoverable AppIntents (`CreateFolder`, `DeleteFolder`, `DeleteRecording`, `RecordVoiceMemoIntent`, `StopRecording`, `OpenFolder`, `SelectRecording`) with explicit confirmation gates and separate MCP annotations (`destructiveHint=True`).
   - **Experimental Option C (Separate Repo Only, Not Core):** Isolated UI/Catalyst `File → Import...` companion for importing external `.m4a`/`.qta` audio through `VoiceMemos.app`'s real Core Data + CloudKit stack.
   - **Explicitly Rejected (Hard No-Go):** Direct SQLite writes to `CloudRecordings.db`, file drops/in-place edits inside `group.com.apple.VoiceMemos.shared/Recordings/`, and private `LinkServices` XPC entitlement bypasses.
3. **[`specs/write-back-feasibility/spec.md`](./specs/write-back-feasibility/spec.md)** — Formal behavioral requirements and scenarios governing the read-only boundary, overlay isolation, and safety gates for any future write-capable companion.
4. **[`tasks.md`](./tasks.md)** — Phased validation spikes (strictly on disposable macOS test accounts / synthetic containers) and Go/No-Go decision checklist.

## Capabilities

### New Capabilities

- `write-back-feasibility`: Formal research findings, safety invariants, Go/No-Go architectural boundaries, and validation spike specifications for writing, importing, annotating, or organizing Voice Memos alongside Apple's ecosystem.

### Modified Capabilities

- None. Existing `murmurs` read-only library, CLI, and MCP contracts are strictly unchanged.

## Impact

- **Codebase:** Adds documentation/specification files under `openspec/` only (`src/murmurs/` and `tests/` untouched).
- **Read-only guarantee:** Strengthens and codifies `murmurs`'s read-only core invariant from `AGENTS.md`, `ROADMAP.md`, and `SECURITY.md`.
- **Dependencies:** Zero runtime dependencies added.
- **User data safety:** Zero real user Voice Memos accessed during research or validation spikes.

## Out of Scope

- Implementing any write/mutation code in `src/murmurs/`.
- Reverse-engineering private Apple XPC protocols or bypassing macOS TCC/SIP/entitlement boundaries.
- Modifying `CloudRecordings.db` or files inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`.
- Adding speech-to-text transcription engines to `murmurs` core.
