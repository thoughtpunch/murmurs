# Spec: Write-Back Feasibility & Safety Boundaries

## ADDED Requirements

### Requirement: Strictly Read-Only Core Invariant
`murmurs` core modules (`src/murmurs/`) SHALL remain strictly read-only with respect to Apple's Voice Memos container (`~/Library/Group Containers/group.com.apple.VoiceMemos.shared/`) and MUST NOT open `CloudRecordings.db` or Apple-managed `.m4a`/`.qta` audio files for writing.

#### Scenario: Core database access forbids mutation
- **WHEN** `murmurs` reads Voice Memos metadata from `CloudRecordings.db`
- **THEN** it MUST connect using SQLite `mode=ro` and read via an isolated snapshot rather than opening the live store read-write
- **AND** no direct `INSERT`, `UPDATE`, or `DELETE` SQL statements SHALL ever be executed against Apple's database.

#### Scenario: Default MCP server exposes read-only tools exclusively
- **WHEN** a user runs the default `murmurs mcp` stdio server
- **THEN** every registered MCP tool MUST declare `readOnlyHint=True` and `destructiveHint=False`
- **AND** no mutating or write-back tool SHALL be enabled in the default server profile.

### Requirement: Prohibition of Direct CloudKit Store and Container File Mutation
Any future write-capable companion or research prototype MUST NOT mutate `CloudRecordings.db`, its `-wal`/`-shm` sidecars, Core Data mirror tables (`ANSCKRECORDMETADATA`, `ACHANGE`, `ATRANSACTION`), or audio files in place inside `group.com.apple.VoiceMemos.shared/Recordings/`.

#### Scenario: Rejecting direct database write proposals
- **WHEN** an implementation proposal targets renaming, moving, importing, or deleting recordings by editing `CloudRecordings.db` directly
- **THEN** the design SHALL be rejected as unsafe due to `NSPersistentCloudKitContainer` persistent history bypass and iCloud sync corruption risk.

#### Scenario: Exported-copy `tsrp` writing enforces container boundary
- **WHEN** a future tool writes or updates a `tsrp` transcript box inside an `.m4a` file
- **THEN** it MUST resolve the output path with `Path.resolve()` and refuse execution if the path lies inside Apple's `group.com.apple.VoiceMemos.shared` container
- **AND** it SHALL only write to an explicit user-chosen export copy outside Apple's container.

### Requirement: Local Shadow Overlay Isolation and Provenance
If a local metadata overlay capability (custom titles, tags, notes, corrected transcripts, or speaker labels) is implemented in a future change, it SHALL store all annotations in a separate user-owned store keyed by Apple's stable `ZUNIQUEID` without modifying Apple's files.

#### Scenario: Overlay metadata preserves Apple source values
- **WHEN** a recording has a local overlay override for title or transcript
- **THEN** the system MUST preserve Apple's original `title` and raw `tsrp` transcript alongside the overlay values
- **AND** deleting or resetting the overlay store SHALL leave Apple's Voice Memos library completely unaffected.

#### Scenario: Speaker attribution requires explicit provenance
- **WHEN** no user-confirmed or external-diarizer speaker overlay exists for a recording
- **THEN** outputs MUST continue to report `"speakers": "not identified"`
- **AND** speaker labels SHALL never be fabricated from raw Apple `tsrp` transcripts.

### Requirement: Safety Gates for Official AppIntents / Shortcuts Write Bridges
If an optional separate companion wraps Apple's discoverable `VoiceMemos.app` AppIntents (`CreateFolder`, `DeleteFolder`, `DeleteRecording`, `RecordVoiceMemoIntent`, `StopRecording`) via `/usr/bin/shortcuts`, it MUST enforce ambiguity checks, explicit confirmation, and MCP destructive annotations.

#### Scenario: Ambiguous title blocks Shortcuts deletion
- **WHEN** a user or agent requests deletion of a recording via a Shortcuts bridge and more than one active (non-evicted) recording shares the target title in `CloudRecordings.db`
- **THEN** the bridge MUST abort before invoking `/usr/bin/shortcuts` and report the colliding recording IDs
- **AND** it MUST NOT pass an ambiguous title to `DeleteRecording`.

#### Scenario: Destructive write companions isolate MCP tool annotations
- **WHEN** an opt-in write companion exposes a mutating or destructive tool over MCP
- **THEN** the tool MUST run in a separate opt-in server or explicit write-enabled profile
- **AND** destructive actions MUST declare `readOnlyHint=False` and `destructiveHint=True` and require explicit human confirmation before execution.

#### Scenario: Hidden AppIntents are not invoked via private APIs
- **WHEN** an Apple AppIntent such as `VoiceMemos.RCImportRecording` or `VoiceMemos.RCCombineRecordings` is marked `isDiscoverable: false`
- **THEN** the companion MUST NOT attempt to invoke it via undocumented private XPC frameworks or entitlement/SIP bypasses
- **AND** it SHALL treat the capability as unavailable until Apple exposes it as a public discoverable intent.

### Requirement: Synthetic and Disposable Environment Isolation for Validation Spikes
All empirical validation spikes testing Shortcuts, `File → Import...`, or `tsrp` round-tripping MUST execute exclusively against synthetic audio files and disposable test macOS user accounts or isolated test libraries, never against a developer's real personal Voice Memos library.

#### Scenario: Research spike uses synthetic audio fixture
- **WHEN** a contributor runs a validation spike for audio import or Shortcuts folder creation
- **THEN** the test MUST generate a synthetic `.m4a` fixture (e.g., sine tone or synthetic TTS clip) in a temporary directory
- **AND** zero personal Voice Memos data SHALL be read, modified, or committed to the repository.
