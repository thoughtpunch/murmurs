# Proposal: `catalyst-ui-bridge-and-tracking` — Tier 2 UI Boundary, macOS AppIntents Watcher & Apple Feedback Package

> **Change type:** Architectural boundary & maintainer-tooling RFC specification (Tier 2 & Ecosystem Tracking from `research-write-voicememos`, using the `spec-driven` OpenSpec schema)
> **Status:** Request for Comments (Draft RFC — zero production code changed yet)
> **Owner:** `thoughtpunch/murmurs`

## Why

Two open operational problems remain from `research-write-voicememos`:

1. **Catalyst UI automation (`File → Import...`, `AXUIElement`)** is the only path expected to invoke Apple's own Core Data + CloudKit stack for external audio import or renaming today, but it requires Accessibility permissions (system-wide UI control), steals foreground focus, and breaks across Catalyst updates. We need a binding specification excluding GUI automation from `thoughtpunch/murmurs` core while setting minimum safety rules if a separate experimental repo (`murmurs-ui-bridge`) is ever built.
2. **Apple already built `VoiceMemos.RCImportRecording` (`isDiscoverable: false`)** in `VoiceMemos.app` 3.2. On a future macOS release, Apple may flip `isDiscoverable: true`, add/remove parameters, change enum cases, or expose UUIDs on `RCRecordingEntity`. Without a full-fidelity read-only diff watcher against `/System/Applications/VoiceMemos.app`, breaking signature changes or newly unlocked public APIs would go unnoticed.

## Prior Art & Reuse Evaluation

- **Existing `murmurs` packaging invariants (`tests/test_packaging.py`):** Already enforces stdlib-only imports across `src/murmurs/`; we extend it with a clean assertion banning `osascript` / `System Events` / `AXUIElement` in `src/murmurs/`.
- **System bundle inspection (`/System/Applications/VoiceMemos.app/Contents/Info.plist` & `Metadata.appintents/extract.actionsdata`):** Pure Python stdlib (`plistlib`, `json`) reads public system app metadata with zero user data access.

## What Changes

1. **Full-Fidelity Sanitized Baseline & Read-Only Diff Watcher (`docs/voicememos-appintents-baseline.json` + `scripts/check_voicememos_intents.py`):**
   - Captures capability-relevant schema fields: action identifiers, `isDiscoverable`, `openAppWhenRun`, parameter names + types + optionality + `LNValueTypeMetadataKeyFileSupportedTypes`, output types, entity properties + types, queries, and enum cases (`ChangeOperation`, `PlaybackType`, `RecordingSettingType`), diffing **both additions and removals**.
   - Clean non-colliding exit codes: `0` (equivalent supported metadata), `3` (valid comparable drift detected — avoiding `argparse`'s exit code `2`!), `1` (missing, unreadable, or unsupported metadata format).
   - Lint `scripts/` in CI (`ruff check src tests scripts`) once added.
2. **Formal Tier 2 Separate-Repo Boundary Contract (`murmurs-ui-bridge`):**
   - Permanently bans GUI/Accessibility scripting from `thoughtpunch/murmurs`.
   - Any deprecation of an external Tier 2 UI import bridge requires **empirical disposable-account import verification** after drift (`exit 3`) is detected (never retiring a working bridge from static plist/AppIntents drift alone), using correlated before/after `CloudRecordings.db` observation.
3. **Apple Feedback Assistant (`FB`) Technical Draft (`docs/apple-feedback-rcimport.md`):**
   - Owned cleanly by this RFC (and referenced by `research-write-voicememos`), distinguishing drafting from submitting and recording an `FB` number.

## Capabilities

### New Capabilities

- `catalyst-ui-boundary`: Hard GUI/Accessibility exclusion from `murmurs` core, full-fidelity read-only `VoiceMemos.app` AppIntents baseline & diff watcher (`exit 0/1/3`), Tier 2 separate-repo safety/deprecation contract, and Apple Feedback Assistant draft.

### Modified Capabilities

- `tests/test_packaging.py` (additive invariant check forbidding GUI/Accessibility scripting in `src/murmurs/`).
- `.github/workflows/ci.yml` (include `scripts/` in `ruff check` once `scripts/` is added).

## Impact

- **Zero runtime risk to `murmurs` core** (no Accessibility permission, zero UI scripting in `src/murmurs/`).
- **Zero user data accessed** (reads `/System/Applications/VoiceMemos.app` system bundle only, or synthetic `--bundle-path` in CI).

## Out of Scope

- Implementing `AXUIElement`, `CGEvent`, or AppleScript `System Events` GUI drivers inside `thoughtpunch/murmurs`.
- Reading or touching any personal Voice Memos data.
