# Tasks: `opsx:research` — Voice Memos Write-Back Validation Spikes & Decision Gate

> **Note:** All tasks below are **research validation spikes and architectural decision gates**. Every empirical test MUST run on a disposable macOS test account with synthetic audio fixtures — never on a personal Voice Memos library.

## 1. Empirical Validation Spikes (Disposable macOS Test Account Only)

- [ ] 1.1 **Spike S1 — Discoverable Shortcuts AppIntents Round-Trip**: On a disposable macOS test user, build minimal `.shortcut` wrappers for `CreateFolder`, `RecordVoiceMemoIntent` / `StopRecording`, and `DeleteRecording` (with synthetic audio). Measure execution via `/usr/bin/shortcuts run`, verify `openAppWhenRun: false` headless behavior, verify `ZEVICTIONDATE` updates in `CloudRecordings.db` (read-only snapshot), and confirm iCloud sync behavior.
- [ ] 1.2 **Spike S1b — Duplicate Title Collision Verification**: Create two synthetic recordings with identical titles on the disposable test account and confirm how `RCRecordingEntityStringQuery` behaves when invoked from Shortcuts (validating the mandatory pre-flight uniqueness guard).
- [ ] 1.3 **Spike S2 — Catalyst `File → Import...` Metadata Preservation**: Import a synthetic `.m4a` containing standard MP4 metadata atoms (`©nam`, `©day`) via `VoiceMemos.app` `File → Import...` on the disposable test account. Record whether `ZCUSTOMLABEL`, `ZDATE`, and automatic on-device `tsrp` transcription populate and sync to iCloud.
- [ ] 1.4 **Spike S3 — Pre-Embedded `tsrp` Preservation on Import**: Import a synthetic `.m4a` containing a pre-populated `tsrp` JSON atom via `File → Import...` on the disposable test account. Determine whether `VoiceMemos.app` preserves the custom `tsrp` box or overwrites/regenerates it via Apple's on-device speech recognizer.
- [ ] 1.5 **Spike S4 — macOS Release Diff Baseline**: Save a sanitized, version-stamped JSON summary of `VoiceMemos.app`'s `extract.actionsdata` action identifiers and `isDiscoverable` flags (macOS 26.7.3 / VoiceMemos 3.2 build 1380) so future macOS betas can be diffed in one command to detect if `RCImportRecording` becomes discoverable.

## 2. Ecosystem & Upstream Engagement

- [ ] 2.1 **Apple Feedback Assistant Filing**: Submit a concise, developer-focused Feedback Assistant enhancement request asking Apple to: (a) mark `VoiceMemos.RCImportRecording` as `isDiscoverable: true`, (b) expose stable UUIDs on `RCRecordingEntity` and `RCFolderEntity`, and (c) add `RenameRecording` and `MoveRecordingToFolder` AppIntents. Record the `FB` number in `research.md`.

## 3. Architectural Go / No-Go Decision Gate

- [ ] 3.1 **Approve/Reject Tier 0 Follow-up Spec (`shadow-overlay-store`)**: Decide whether to open an implementation OpenSpec for a local, read-only-core-compatible Shadow Overlay Store (keyed by `ZUNIQUEID`) supporting custom titles, tags, notes, corrected transcripts, and explicit user-supplied speaker labels.
- [ ] 3.2 **Approve/Reject Tier 1 Follow-up Spec (`murmurs-shortcuts` companion)**: Based on Spike S1 results, decide whether a separate opt-in Shortcuts bridge package justifies the maintenance and user-setup overhead for `CreateFolder` / `Record` / guarded `DeleteRecording`.
- [ ] 3.3 **Confirm Tier 2 (UI Scripting) & Tier 3 (Direct DB/FS Write) Rejection**: Record formal maintainer sign-off keeping UI scripting out of `murmurs` core and direct `CloudRecordings.db` / in-place container writes permanently prohibited.
