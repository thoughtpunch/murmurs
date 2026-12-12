# Tasks: `opsx:research` — Voice Memos Write-Back Validation Spikes & Decision Gate

> **Note:** All tasks below are **research validation spikes and architectural decision gates**. Every empirical test MUST run on a disposable macOS test user account (with a separate test iCloud identity when testing sync) using synthetic audio fixtures — never on a personal Voice Memos library.

## 1. Empirical Validation Spikes (Disposable macOS Test Account Only)

- [ ] 1.1 **Spike S1 — Discoverable Shortcuts AppIntents Round-Trip**: On a disposable macOS test user, build minimal `.shortcut` wrappers for `CreateFolder`, `RecordVoiceMemoIntent` / `StopRecording`, and `DeleteRecording` (with synthetic audio). Measure execution via `/usr/bin/shortcuts run`, verify `openAppWhenRun: false` headless behavior, verify `ZEVICTIONDATE` updates in a read-only `include_deleted=True` snapshot (confirming eviction-schema presence), and verify iCloud sync behavior.
- [ ] 1.2 **Spike S1b — `RCRecordingEntityStringQuery` Matching, Folder Cascade & Failure Modes**: On the disposable test account, test identical titles, case/Unicode variants, prefix and substring collisions, `DeleteFolder` recording cascade behavior, permission denial, delayed Core Data writes, and verify which DB column (`ZENCRYPTEDTITLE`, `ZCUSTOMLABEL`, `ZCUSTOMLABELFORSORTING`) `RCRecordingEntity.name` reflects.
- [ ] 1.3 **Spike S2 — Catalyst `File → Import...` Metadata Preservation**: Import a synthetic `.m4a` containing standard MP4 metadata atoms (`©nam`, `©day`) via `VoiceMemos.app` `File → Import...` on the disposable test account. Record whether `ZCUSTOMLABEL`, `ZDATE`, automatic on-device `tsrp` transcription, and iCloud sync populate cleanly.
- [ ] 1.4 **Spike S3 — Pre-Embedded `tsrp` Preservation on Import**: Import a synthetic `.m4a` containing a pre-populated `moov/trak/udta/tsrp` box (`runs`/`attributeTable`, `[start_s, end_s]`) via `File → Import...` on the disposable test account. Determine whether `VoiceMemos.app` preserves the custom `tsrp` box or overwrites/regenerates it via Apple's on-device speech recognizer.

## 2. Ecosystem & Upstream Tracking (Owned by Sibling RFC `catalyst-ui-bridge-and-tracking`)

- [ ] 2.1 Reference and track the committed read-only `extract.actionsdata` baseline snapshot and diff watcher (`catalyst-ui-bridge-and-tracking`).
- [ ] 2.2 After drafting the Apple Feedback Assistant report (`catalyst-ui-bridge-and-tracking`), submit it to Apple Feedback Assistant and record the resulting `FB` number in `research.md`.

## 3. Architectural Go / No-Go Decision Gate

- [ ] 3.1 **Approve/Reject Tier 0 RFC (`shadow-overlay-store`)**: Review standalone RFC PR and decide whether to proceed to `/opsx:apply`.
- [ ] 3.2 **Approve/Reject Tier 1 RFC (`shortcuts-appintents-bridge`)**: Based on Spike S1 and Spike S1b results, decide whether a separate `murmurs-shortcuts` distribution justifies maintenance and user-setup overhead.
- [ ] 3.3 **Approve/Reject Exported-Copy `tsrp` Writer RFC (`exported-tsrp-writer`)**: Review standalone RFC PR for self-contained `.m4a` archival export.
- [ ] 3.4 **Confirm Tier 2 (UI Scripting) & Tier 3 (Direct DB/FS Write) Rejection**: Record formal maintainer sign-off keeping UI scripting and direct `CloudRecordings.db` / in-place container writes permanently prohibited in `thoughtpunch/murmurs` (updating `AGENTS.md` / `ROADMAP.md` only if any future accepted RFC explicitly amends a non-goal).
