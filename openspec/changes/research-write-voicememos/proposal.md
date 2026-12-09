# Proposal: `opsx:research` — Writing, Creating, and Editing Apple Voice Memos Back into the Ecosystem

> **Change type:** Research & architectural decision specification (project label `opsx:research`, using the `spec-driven` OpenSpec schema — **zero production write code in `murmurs` core**)
> **Status:** Request for Comments (Draft RFC for maintainer review & Go/No-Go decision)
> **Owner:** `thoughtpunch/murmurs`

## Why

`murmurs` (`v0.2.0`) solves the **read, search, and export** side of Apple Voice Memos cleanly: read-only SQLite Online Backup snapshots (`mode=ro`), zero-dependency `.m4a` (`tsrp`) and `.qta` (`meta → keys + ilst → data`) transcript extraction, local FTS5 indexing (`murmurs-index.sqlite`), and `.md`/`.srt`/`.vtt`/`.json` export.

Once agents and power users can read memos reliably, the immediate follow-up question is:

> **What would it take to write, create, import, rename, organize, edit transcripts, or delete Voice Memos *back* into Apple's Voice Memos ecosystem (macOS + iCloud sync to iOS/iPadOS/watchOS)?**

Because Apple Voice Memos is a closed, Mac Catalyst, `NSPersistentCloudKitContainer`-backed system app with **no AppleScript dictionary, no URL scheme, and no public document import handler**, naive write approaches (like editing `CloudRecordings.db` directly or dropping `.m4a` files into `group.com.apple.VoiceMemos.shared/Recordings/`) risk **iCloud sync conflicts, silent overwrites, or permanent Core Data database corruption**.

Before writing a single line of mutating code—or risking `murmurs`'s core read-only trust contract (which lets clients safely auto-approve all 5 default MCP tools via `readOnlyHint=True`)—we need a rigorous, primary-source technical investigation and a formal architectural boundary specification.

## Prior Art & Reuse Evaluation

- **Existing `murmurs` modules (`src/murmurs/library.py`, `tsrp.py`, `store.py`, `export.py`, `mcp_server.py`):** Already establish the safe read-only SQLite `mode=ro` + Online Backup API snapshot, overlap containment checks (`export._check_non_overlapping`), `ZEVICTIONDATE` Recently Deleted awareness, and `0700`/`0600` private storage conventions. All follow-up specs reuse these primitives rather than inventing parallel DB readers.
- **External prior art (`mattt/TSRP`, `jessedc/apple-voice-memos`, `uasi/extract-apple-voice-memos-transcript`, `jwulff/apple-voice-memo-mcp`):** All established tools in the ecosystem are read/extract-only; none safely mutate `CloudRecordings.db` across `NSPersistentCloudKitContainer`.
- **Apple system interfaces (`VoiceMemos.app` 3.2 `Metadata.appintents/extract.actionsdata`):** Inspected directly (read-only system bundle metadata, zero user data) to verify exact public vs hidden AppIntents rather than relying on hearsay.

## What Changes

This research RFC introduces **no runtime code changes** to `src/murmurs/`. It adds the umbrella OpenSpec research package under `openspec/changes/research-write-voicememos/`:

1. **[`research.md`](./research.md)** — Primary-source technical investigation of `VoiceMemos.app` 3.2 (build 1380, macOS 26.7.3), explicitly labeling every claim by evidence tier (*bundle-observed*, *repository-observed*, *Apple-documented*, or *pending disposable-account spikes S1–S3*).
2. **[`design.md`](./design.md)** — Concrete architectural decision options and recommended split keeping `murmurs` core **100% read-only**.
3. **[`specs/write-back-feasibility/spec.md`](./specs/write-back-feasibility/spec.md)** — Formal behavioral requirements and scenarios governing the read-only boundary, overlay isolation, and safety gates for any future write-capable companion.
4. **[`tasks.md`](./tasks.md)** — Phased validation spikes (strictly on disposable macOS test accounts / synthetic containers) and Go/No-Go decision checklist.

## Capabilities

### New Capabilities

- `write-back-feasibility`: Formal research findings, safety invariants, Go/No-Go architectural boundaries, and validation spike specifications for writing, importing, annotating, or organizing Voice Memos alongside Apple's ecosystem.

### Related Sibling RFC Specifications

Each actionable track identified by this research has its own standalone RFC OpenSpec under `openspec/changes/` (and its own dedicated RFC pull request for independent review):

- **`shadow-overlay-store`** *(Tier 0 — Recommended)*: Local zero-dependency SQLite overlay keyed by `ZUNIQUEID` with undo history, FTS5 merge, portable JSON backup/sync, and separate-entrypoint MCP overlay writes.
- **`shortcuts-appintents-bridge`** *(Tier 1 — Separate Companion Package)*: Isolated `murmurs-shortcuts` companion wrapping official discoverable AppIntents with defense-in-depth collision guards and out-of-band human confirmation.
- **`exported-tsrp-writer`** *(Exported-Copy Utility)*: Pure-stdlib ISO-BMFF `tsrp` box writer (`moov/trak/udta/tsrp`, modern `runs`/`attributeTable` `[start_s, end_s]` format) strictly outside Apple's container with `stco`/`co64` offset recalculation and full timing round-trip verification.
- **`catalyst-ui-bridge-and-tracking`** *(Tier 2 Boundary & Watcher)*: Hard GUI-automation exclusion from core, read-only macOS `extract.actionsdata` diff watcher, and Apple Feedback Assistant (`RCImportRecording`) package.
- **`distribution-homebrew-and-uvx`** *(Distribution)*: Post-publish PyPI `uvx` + MCP protocol smoke test, `thoughtpunch/homebrew-tap` core formula, and 100% synthetic terminal demo asset pipeline.

### Modified Capabilities

- None. Existing `murmurs` read-only library, CLI, and MCP contracts are strictly unchanged.

## Impact

- **Codebase:** Adds specification files under `openspec/` only (`src/murmurs/` and `tests/` untouched).
- **Read-only guarantee:** Strengthens and codifies `murmurs`'s read-only core invariant from `AGENTS.md`, `ROADMAP.md`, and `SECURITY.md`.
- **Dependencies:** Zero runtime dependencies added.
- **User data safety:** Zero real user Voice Memos accessed during research or validation spikes.

## Out of Scope

- Implementing any write/mutation code in `src/murmurs/`.
- Reverse-engineering private Apple XPC protocols or bypassing macOS TCC/SIP/entitlement boundaries.
- Modifying `CloudRecordings.db` or files inside `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`.
- Adding speech-to-text transcription engines to `murmurs` core.
