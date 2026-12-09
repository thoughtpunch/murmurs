# Spec: Write-Back Feasibility & Safety Boundaries

## Purpose

Define the binding read-only core invariants, write-path safety boundaries, prohibition of direct `CloudRecordings.db` / Apple container mutation, and disposable-account empirical spike isolation rules governing all write-back research and sibling RFC specifications for `thoughtpunch/murmurs`.

## ADDED Requirements

### Requirement: Strictly Read-Only Core Invariant
`murmurs` core modules (`src/murmurs/`) SHALL remain strictly read-only with respect to Apple's Voice Memos container (`~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`) and MUST NOT open `CloudRecordings.db` or Apple-managed `.m4a`/`.qta` audio files for writing.

#### Scenario: Core database access forbids mutation
- **WHEN** `murmurs` reads Voice Memos metadata from `CloudRecordings.db`
- **THEN** it MUST connect using SQLite `mode=ro` and read via an isolated Online Backup API snapshot rather than opening the live store read-write
- **AND** no direct `INSERT`, `UPDATE`, or `DELETE` SQL statements SHALL ever be executed against Apple's database.

#### Scenario: Default MCP server exposes read-only tools exclusively
- **WHEN** a user runs the default `murmurs mcp` stdio server
- **THEN** every registered MCP tool MUST declare `readOnlyHint=True` and `destructiveHint=False`
- **AND** no mutating or write-back tool SHALL be registered in the default server profile.

### Requirement: Prohibition of Direct CloudKit Store and Container File Mutation
Any future write-capable companion or research prototype MUST NOT mutate `CloudRecordings.db`, its `-wal`/`-shm` sidecars, Core Data mirror tables (`ANSCK*`, `ACHANGE`, `ATRANSACTION`), or audio files in place inside `group.com.apple.VoiceMemos.shared/Recordings/` or an active read-only `--library` directory.

#### Scenario: Rejecting direct database write proposals
- **WHEN** an implementation proposal targets renaming, moving, importing, or deleting recordings by editing `CloudRecordings.db` directly
- **THEN** the design SHALL be rejected as unsafe due to `NSPersistentCloudKitContainer` persistent history bypass and iCloud sync corruption risk.

#### Scenario: Exported-copy `tsrp` writing enforces container and active library boundary
- **WHEN** a future tool writes or updates a `tsrp` transcript box inside an `.m4a` file
- **THEN** it MUST resolve the output path and parent directory against both `~/Library/Group Containers/group.com.apple.VoiceMemos.shared` and the active `--library` root and refuse execution if the path lies inside either protected root
- **AND** it SHALL only write to an explicit non-protected exported copy.

### Requirement: Local Shadow Overlay Isolation and Provenance
If a local metadata overlay capability (custom titles, tags, notes, corrected transcripts, or user-confirmed speaker annotations) is implemented in a future change, it SHALL store all annotations in a separate durable user-owned store outside both Apple's container and `murmurs`'s rebuildable cache, keyed by Apple's `ZUNIQUEID`.

#### Scenario: Overlay metadata preserves Apple source values
- **WHEN** a recording has a local overlay override for title or transcript
- **THEN** the system MUST preserve Apple's original `title` and raw `tsrp` transcript alongside the overlay values
- **AND** deleting or resetting the overlay store SHALL leave Apple's Voice Memos library completely unaffected.

#### Scenario: Apple speaker contract remains unbroken
- **WHEN** any recording is read or exported
- **THEN** the existing `"speakers"` field for Apple source data MUST remain `"not identified"`
- **AND** any future user-confirmed speaker annotations MUST live in a separate additive field with explicit provenance rather than fabricating speaker attribution from raw `tsrp` text.

### Requirement: Safety Gates for Official AppIntents / Shortcuts Write Bridges
If an optional separate companion distribution wraps Apple's discoverable `VoiceMemos.app` AppIntents via `/usr/bin/shortcuts`, it MUST enforce out-of-band human confirmation for destructive operations, defense-in-depth targeting checks, and strict exclusion of hidden AppIntents.

#### Scenario: Autonomous agent cannot self-approve destructive deletion
- **WHEN** an AI agent attempts to invoke a destructive recording deletion without verified out-of-band human approval bound to the exact target and preview
- **THEN** the companion MUST fail closed and execute zero mutations.

#### Scenario: Hidden AppIntents are not invoked via private APIs
- **WHEN** an Apple AppIntent such as `VoiceMemos.RCImportRecording` or `VoiceMemos.RCCombineRecordings` is marked `isDiscoverable: false`
- **THEN** the companion MUST NOT attempt to invoke it via undocumented private XPC frameworks or entitlement/SIP bypasses
- **AND** it SHALL treat the capability as unavailable until Apple exposes it as a public discoverable intent and empirical validation passes.

### Requirement: Synthetic and Disposable Environment Isolation for Validation Spikes
All empirical validation spikes testing Shortcuts, `File → Import...`, or `tsrp` round-tripping MUST execute exclusively against synthetic audio files and disposable test macOS user accounts (with dedicated test iCloud identity when testing sync), never against a developer's real personal Voice Memos library.

#### Scenario: Research spike uses synthetic audio fixture on disposable account
- **WHEN** a contributor runs a validation spike for audio import or Shortcuts actions
- **THEN** the test MUST generate a synthetic `.m4a` fixture in a temporary directory inside a disposable macOS test account
- **AND** zero personal Voice Memos data SHALL be read, modified, or committed to the repository.
