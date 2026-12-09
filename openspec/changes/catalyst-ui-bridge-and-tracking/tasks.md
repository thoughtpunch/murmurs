# Tasks: `catalyst-ui-bridge-and-tracking`

## 1. Full-Fidelity AppIntents Baseline & Read-Only Diff Watcher

- [ ] 1.1 Capture and commit sanitized baseline `docs/voicememos-appintents-baseline.json` from `/System/Applications/VoiceMemos.app` (macOS 26.7.3, VoiceMemos 3.2 build 1380) preserving action flags, parameter names/types/optionality/supported UTTypes, output types, entity properties/types, queries, and enum cases (zero user data).
- [ ] 1.2 Implement zero-dependency read-only `scripts/check_voicememos_intents.py` (`--bundle-path`, `--baseline`) diffing additions, removals, and type/flag changes with exit codes `0` (equivalent), `3` (valid comparable drift), and `1` (missing/malformed/unsupported).
- [ ] 1.3 Add `scripts/` to `ruff check` in `.github/workflows/ci.yml` and add synthetic bundle fixture tests covering match (`0`), `RCImportRecording` flip (`3`), parameter optionality/type change (`3`), enum/action removal (`3`), and malformed/missing bundle (`1`).

## 2. Apple Feedback Assistant Draft & Core Packaging Guard

- [ ] 2.1 Draft developer-focused Apple Feedback Assistant submission in `docs/apple-feedback-rcimport.md` covering `VoiceMemos.RCImportRecording` discoverability, `RCRecordingEntity`/`RCFolderEntity` UUID exposure, and `RenameRecording`/`MoveRecordingToFolder` AppIntents (distinct from external submission & recording `FB` ID).
- [ ] 2.2 Add a packaging test assertion in `tests/test_packaging.py` confirming zero `osascript` / `System Events` / `AXUIElement` usage in `src/murmurs/`.
