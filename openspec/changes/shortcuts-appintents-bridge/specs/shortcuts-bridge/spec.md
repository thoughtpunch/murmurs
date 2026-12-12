# Spec: Separate Official Shortcuts/AppIntents Companion (`shortcuts-bridge`)

## Purpose

Define the strict packaging isolation, narrow discoverable-AppIntents allowlist, defense-in-depth collision guards, and out-of-band human confirmation requirements for an optional separate companion distribution (`thoughtpunch/murmurs-shortcuts`) conditional on disposable-account validation spikes S1 and S1b.

## ADDED Requirements

### Requirement: Separate Distribution Isolation and Discoverable-Only Allowlist
The Shortcuts bridge SHALL ship strictly as a separate distribution (`thoughtpunch/murmurs-shortcuts`), MUST NOT add console scripts or mutating code to `thoughtpunch/murmurs`, and SHALL invoke only approved discoverable `VoiceMemos.app` AppIntents via `/usr/bin/shortcuts`.

#### Scenario: Hidden AppIntents and `DeleteFolder` are excluded from v1
- **WHEN** the companion's CLI or MCP surface is inspected
- **THEN** hidden `isDiscoverable: false` intents (`RCImportRecording`, `RCCombineRecordings`, `ToggleRecording`, `RCControlCenterToggleRecording`) and `DeleteFolder` MUST NOT be exposed or invoked.

#### Scenario: Live microphone recording is excluded from autonomous MCP
- **WHEN** `murmurs-shortcuts mcp` advertises its tools
- **THEN** `RecordVoiceMemoIntent` (`record-start`) MUST NOT be exposed as an autonomous MCP tool
- **AND** any MCP tool interacting with `VoiceMemos.app` / iCloud MUST declare `openWorldHint=true` and `readOnlyHint=false` when changing app state or creating folders.

#### Scenario: Subprocess invocation avoids shell injection
- **WHEN** the companion executes `/usr/bin/shortcuts`
- **THEN** it MUST invoke `/usr/bin/shortcuts` with `shell=False`, pass input via a temporary `0600` UTF-8 file (`--input-path`, deleted in `finally`), and reject NUL bytes, control characters, or inputs longer than 128 characters.

### Requirement: Out-of-Band Human Confirmation for Destructive Deletion
Destructive recording deletion SHALL fail closed unless verified out-of-band human approval bound to the exact target preview is obtained outside the AI agent's control.

#### Scenario: Autonomous MCP client cannot self-approve deletion
- **WHEN** an MCP client attempts to trigger `DeleteRecording` without verified out-of-band human approval in the client/OS UI
- **THEN** the companion MUST fail closed (or omit the tool entirely) and execute zero mutations.

#### Scenario: Non-interactive CLI invocation cannot bypass deletion confirmation
- **WHEN** `murmurs-shortcuts delete-recording <id>` is invoked from a non-TTY / piped shell (such as an agent tool call) without an interactive human confirmation channel
- **THEN** it MUST abort without invoking `/usr/bin/shortcuts`.

### Requirement: Defense-in-Depth Collision Guard (Python + In-Shortcut)
Before executing `DeleteRecording` (only after Spike S1b passes), both the Python pre-flight check and the Shortcut blueprint SHALL verify unambiguous single-recording identity.

#### Scenario: Case-folded substring overlap across active, deleted, or skipped rows aborts deletion
- **WHEN** a user targets recording `id_a` titled `"Standup"` and another row (active, Recently Deleted, or skipped by `rows_from_db`) has title `"Weekly Standup"`
- **THEN** the Python pre-flight guard (querying `include_deleted=True` plus raw `ZCLOUDRECORDING` titles with precedence `ZENCRYPTEDTITLE -> ZCUSTOMLABEL -> ZCUSTOMLABELFORSORTING -> "Untitled"`) MUST abort before invoking `/usr/bin/shortcuts` and list the colliding IDs.

#### Scenario: Already-deleted or missing recording aborts cleanly
- **WHEN** `delete-recording` targets a missing ID or a recording whose `deleted_at` is already populated in the `include_deleted=True` snapshot
- **THEN** the companion MUST abort without invoking `/usr/bin/shortcuts`.

#### Scenario: In-Shortcut blueprint verifies count, exact name, and creation date
- **WHEN** the `Murmurs: Delete Recording` Shortcut resolves entities from input
- **THEN** the blueprint MUST assert `Count == 1`, exact `name` match, and `creationDate` match before invoking `DeleteRecording`, stopping with an error otherwise.

### Requirement: Safe Timeout Handling and No Auto-Retry
If `/usr/bin/shortcuts` exceeds its timeout, the companion SHALL treat the outcome as unknown, verify state via bounded read-only polling, and never automatically retry.

#### Scenario: Subprocess timeout reports unknown outcome without retry
- **WHEN** `/usr/bin/shortcuts run` times out after 30 seconds
- **THEN** the companion MUST report `outcome_unknown`, poll a fresh `include_deleted=True` snapshot up to a bounded deadline, report observed state, and MUST NOT automatically re-run the Shortcut.

### Requirement: Shortcut Binding and Read-Only Preflight Diagnostics
`murmurs-shortcuts doctor` SHALL inspect `/usr/bin/shortcuts list --show-identifiers` read-only without executing any Shortcut.

#### Scenario: Missing required shortcut is diagnosed without side effects
- **WHEN** `murmurs-shortcuts doctor` runs and a required `Murmurs: *` shortcut is missing
- **THEN** it MUST report the missing shortcut and setup blueprint instructions without executing any shortcut.
