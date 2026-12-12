# Spec: Catalyst UI Boundary & macOS AppIntents Watcher (`catalyst-ui-boundary`)

## Purpose

Enforce permanent exclusion of macOS GUI/Accessibility scripting from `thoughtpunch/murmurs` core, specify a full-fidelity read-only `VoiceMemos.app` AppIntents baseline and diff watcher with clean exit codes (`0`/`1`/`3`), and define the empirical deprecation gate for any external Tier 2 UI bridge.

## ADDED Requirements

### Requirement: Permanent Exclusion of GUI/Accessibility Scripting from `murmurs` Core
`thoughtpunch/murmurs` core modules SHALL NOT invoke `AXUIElement`, `CGEvent`, AppleScript `System Events`, or Catalyst GUI automation, and SHALL NOT require macOS Accessibility permissions.

#### Scenario: Packaging invariant forbids GUI scripting in `src/murmurs/`
- **WHEN** `tests/test_packaging.py` audits `src/murmurs/`
- **THEN** zero modules in `src/murmurs/` SHALL reference `osascript`, `System Events`, `AXUIElement`, or Accessibility APIs.

### Requirement: Full-Fidelity Read-Only `VoiceMemos.app` AppIntents Diff Watcher
A zero-dependency read-only script SHALL compare a `VoiceMemos.app` bundle's `Info.plist` and `extract.actionsdata` (including action flags, parameter types, optionality, supported file UTTypes, output types, entity properties, queries, and enum cases) against `docs/voicememos-appintents-baseline.json` without accessing any user Voice Memos.

#### Scenario: Equivalent bundle metadata exits with status 0
- **WHEN** `check_voicememos_intents.py` inspects a synthetic or live `VoiceMemos.app` bundle matching the baseline
- **THEN** it MUST exit with status `0` and report no drift.

#### Scenario: Additions, removals, type changes, or discoverability flips exit with status 3
- **WHEN** `check_voicememos_intents.py` inspects a valid bundle where `RCImportRecording.isDiscoverable` flips to `true`, a parameter optionality/type changes, an enum case is removed, or an entity property is added
- **THEN** it MUST exit with status `3` (distinct from `argparse`'s exit code `2`) and print a structured diff highlighting every addition, removal, and modification.

#### Scenario: Missing, unreadable, or unsupported bundle metadata exits with status 1
- **WHEN** the target bundle path does not exist, contains malformed JSON/plist, or has an unsupported top-level schema
- **THEN** the script MUST emit a clear diagnostic message and exit with status `1` without an unhandled traceback.

### Requirement: Tier 2 Separate-Repo Safety and Empirical Deprecation Gate
Any experimental Catalyst UI import companion created in a separate repository SHALL refuse headless/locked-screen execution, verify imports with correlated before/after read-only snapshots, and retire UI import only after empirical native-import verification passes.

#### Scenario: Headless execution of UI automation is refused
- **WHEN** an experimental Tier 2 UI bridge is invoked over SSH or without an unlocked interactive desktop session
- **THEN** it MUST abort before emitting any UI events.

#### Scenario: Static AppIntents drift alone does not prematurely retire a working external UI bridge
- **WHEN** `check_voicememos_intents.py` exits `3` indicating `RCImportRecording` became discoverable or new `CFBundleDocumentTypes` appeared
- **THEN** maintainers MUST run a disposable-account empirical import and iCloud sync test before deprecating any external Tier 2 UI bridge.
