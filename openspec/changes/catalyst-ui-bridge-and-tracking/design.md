# Design: `catalyst-ui-bridge-and-tracking`

## Context

`VoiceMemos.app` 3.2 (build 1380) exposes its entire public/internal AppIntents contract in `/System/Applications/VoiceMemos.app/Contents/Info.plist` and `Contents/Resources/Metadata.appintents/extract.actionsdata`. Recording only parameter names would miss breaking changes in parameter types, optionality, supported file UTTypes (`LNValueTypeMetadataKeyFileSupportedTypes`), or enum cases (`RecordingSettingType.enhanceRecording`, `ChangeOperation.toggle`, `PlaybackType`).

## Goals / Non-Goals

### Goals
- Capture a complete, deterministic, capability-relevant sanitized baseline JSON (`docs/voicememos-appintents-baseline.json`) with zero user data.
- Detect both additions AND removals/type changes via a zero-dependency read-only watcher (`scripts/check_voicememos_intents.py`) with unambiguous exit codes (`0`, `1`, `3`).
- Permanently keep Catalyst GUI / Accessibility scripting out of `thoughtpunch/murmurs`.
- Require empirical disposable-account validation before retiring any external Tier 2 bridge when drift is detected.
- Own the Apple Feedback Assistant draft (`docs/apple-feedback-rcimport.md`) cleanly.

### Non-Goals
- Building a Catalyst UI driver inside `thoughtpunch/murmurs`.
- Invoking `RCImportRecording` via private `LinkServices` XPC.

## Decisions

### Decision 1: Full-Fidelity Sanitized Baseline & Exit Codes (`0` / `1` / `3`)
`docs/voicememos-appintents-baseline.json` stores sorted, deterministic public metadata:
- `macos_version`: `"26.7.3"`, `app_version`: `"3.2"`, `app_build`: `"1380"`
- `info_plist`: `url_types`, `document_types`, `applescript_enabled`, `scripting_definition`, `exported_utis`
- `actions`: sorted map `identifier -> {fullyQualifiedTypeName, isDiscoverable, openAppWhenRun, outputType, parameters: [{name, isOptional, valueType, supportedFileTypes}]}`
- `entities`: sorted map `identifier -> [{identifier, valueType}]`
- `queries`: sorted map `identifier -> {parameters}`
- `enums`: sorted map `identifier -> [case_identifier...]`

`scripts/check_voicememos_intents.py` (`--bundle-path`, `--baseline`):
- Reads bundle metadata strictly read-only (works on Linux/macOS CI using synthetic `--bundle-path` fixtures).
- Diffs **additions, removals, flag flips, parameter type/optionality changes, supported UTType changes, entity property changes, and enum case changes**.
- **Unambiguous exit codes:**
  - `0`: Bundle metadata is structurally equivalent to baseline.
  - `3`: Valid comparable metadata parsed, and schema drift was detected (avoids colliding with Python `argparse`'s exit code `2` for CLI usage errors!).
  - `1`: Target bundle missing, unreadable, malformed JSON/plist, or unsupported `extract.actionsdata` top-level structure.

### Decision 2: Tier 2 Separate-Repo Contract & Empirical Deprecation Gate
If an experimental Catalyst UI bridge (`murmurs-ui-bridge`) is maintained in a separate repository:
1. **Separate repository & install:** Never a dependency or console script of `thoughtpunch/murmurs`.
2. **Explicit TCC disclosure:** Warn clearly that Accessibility grants system-wide UI control.
3. **Interactive desktop session check:** Refuse execution over SSH or locked-screen sessions before emitting any UI events.
4. **Correlated import verification:** Verify imported identity using a correlated before/after read-only `CloudRecordings.db` observation (checking filename/title/duration/timestamp delta, since unrelated iCloud sync can also insert rows concurrently).
5. **Empirical deprecation gate (never static-only):** When `check_voicememos_intents.py` exits `3` showing `RCImportRecording.isDiscoverable == true` or new `CFBundleDocumentTypes`, trigger a **disposable-account native import & iCloud sync test**. Retire the external Tier 2 UI route ONLY after that empirical test passes.

### Decision 3: Apple Feedback Assistant Package (`docs/apple-feedback-rcimport.md`)
Draft a concise, developer-focused Feedback Assistant report citing exact `VoiceMemos.app` 3.2 (build 1380) identifiers:
1. Flip `isDiscoverable` from `false` to `true` on `VoiceMemos.RCImportRecording` (`audioFile: IntentFile`, `title: String?`).
2. Expose a stable immutable UUID (`id`) on `RCRecordingEntity` and `RCFolderEntity` and support ID lookup in their queries.
3. Add `RenameRecording` and `MoveRecordingToFolder` AppIntents (`openAppWhenRun: false`).
*(Submission by maintainer and recording the resulting `FB` number are tracked distinctly from drafting.)*
