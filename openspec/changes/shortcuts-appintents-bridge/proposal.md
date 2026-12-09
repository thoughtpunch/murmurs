# Proposal: `shortcuts-appintents-bridge` — Separate Companion Package for Official Discoverable AppIntents

> **Change type:** External companion package RFC specification (Tier 1 from `research-write-voicememos`, using the `spec-driven` OpenSpec schema)
> **Status:** Request for Comments — **BLOCKED on Spike S1 and Spike S1b in `research-write-voicememos`**
> **Owner:** Separate companion distribution `murmurs-shortcuts` (NOT bundled inside `thoughtpunch/murmurs` core)

## Why

Primary-source inspection of `VoiceMemos.app` 3.2 (`Metadata.appintents/extract.actionsdata`) established that **10 of 14 AppIntents** are discoverable via Shortcuts (`/usr/bin/shortcuts`).

Two adversarial design reviews surfaced four hard constraints that shape this RFC:
1. **Packaging & roadmap boundary:** PEP 621 `[project.scripts]` console scripts cannot be gated by optional extras—putting `murmurs-shortcuts` inside `thoughtpunch/murmurs` would install a mutating binary for every `murmurs` user and violate `ROADMAP.md` ("Writing to Apple's library" non-goal) and `AGENTS.md` Rule #3. Therefore, this companion MUST live in a **separate distribution/repository** (`thoughtpunch/murmurs-shortcuts`) depending on `murmurs` as a read-only library.
2. **Self-approvable MCP tokens are NOT human-in-the-loop:** Returning a confirmation token from `prepare_delete_recording` to the same MCP client allowed to call `confirm_delete_recording` gives zero defense against indirect prompt injection. Destructive operations (`DeleteRecording`) MUST either require verified out-of-band human confirmation (outside agent control) or be **excluded from MCP completely**.
3. **Apple folder deletion cascades to recordings & 30-day recovery is not guaranteed:** Per Apple's Voice Memos User Guide, deleting a folder moves all contained recordings to Recently Deleted, and users can configure Voice Memos to clear deleted items *immediately*. Thus `DeleteFolder` is **excluded from v1**, and `DeleteRecording` cannot rely on 30-day recovery as a safety net.
4. **Live microphone capture (`RecordVoiceMemoIntent`) is privacy-sensitive:** Exposing `record-start` over MCP lets a prompt-injected agent silently activate the user's microphone. Live recording MUST remain CLI-only (or gated by out-of-band human approval).

## Prior Art & Reuse Evaluation

- **Reuses `murmurs` as a read-only dependency:** Imports `murmurs.library.read_recordings(library, include_deleted=True)` for pre-flight collision guards and post-flight verification without duplicating SQLite snapshot logic.
- **macOS `/usr/bin/shortcuts` (`list --show-identifiers`, `run`):** Uses Apple's official CLI rather than AppleScript UI scripting or undocumented private `LinkServices` XPC.

## What Changes

Specifies a **strictly separate distribution (`thoughtpunch/murmurs-shortcuts`)** — zero code changes to `thoughtpunch/murmurs`:

1. **Discoverable-Only Allowlist (v1 Narrow Scope):**
   - **Additive CLI + MCP:** `CreateFolder` (`create-folder`).
   - **Foreground UI Navigation (CLI + optional MCP):** `OpenFolder`, `SelectRecording`, `SearchRecordings`, `PlaybackVoiceMemoIntent` (explicitly marked as changing external app state, `openWorldHint=True`).
   - **Privacy-Sensitive Live Capture (CLI-Only):** `RecordVoiceMemoIntent`, `StopRecording` (excluded from autonomous MCP).
   - **Destructive (`DeleteRecording`) — CLI-Only with Out-of-Band Human Approval & Held Behind Spike S1b:** Excluded from autonomous MCP (unless host supports verified out-of-band human confirmation); requires interactive TTY prompt (or native OS confirmation dialog) + **in-Shortcut** count/exact-name/creation-date verification + Python pre-flight substring collision guard across `include_deleted=True` + raw DB row check.
   - **Explicitly Excluded from v1:** `DeleteFolder` (cascades to contained recordings; requires future `read_folders()` + empty-folder-only check), plus all hidden `isDiscoverable: false` intents (`RCImportRecording`, `RCCombineRecordings`).
2. **Timeout & Post-Flight Safety:** Treats `/usr/bin/shortcuts` timeout (`30s`) as `outcome_unknown` (since timeout does not cancel an in-flight Shortcut), polls post-flight read-only snapshot up to a deadline, and prohibits automatic retry.
3. **Auditable Shortcut Blueprints & `murmurs-shortcuts doctor`:** Binds operator-installed shortcuts by identifier (`shortcuts list --show-identifiers`), documents every action transparently, and explicitly notes that Shortcut contents remain operator-trusted code.

## Capabilities

### New Capabilities

- `shortcuts-bridge`: Separate companion package (`murmurs-shortcuts`) wrapping a strictly narrowed set of official discoverable `VoiceMemos.app` AppIntents with out-of-band human confirmation, defense-in-depth in-Shortcut + Python collision guards, and honest MCP annotations.

### Modified Capabilities

- None to `thoughtpunch/murmurs` (`src/murmurs/`, `ROADMAP.md`, and `AGENTS.md` remain strictly unchanged).

## Impact

- **`thoughtpunch/murmurs` users:** Zero impact; nothing installed or modified in `murmurs`.
- **TCC permissions:** Automation for Shortcuts (never Accessibility, never direct writes to `CloudRecordings.db`).

## Out of Scope

- Bundling `murmurs-shortcuts` inside `thoughtpunch/murmurs` or its `pyproject.toml` `[project.scripts]`.
- Direct `CloudRecordings.db` writes or private `LinkServices` XPC invocation of `RCImportRecording` / `RCCombineRecordings`.
- `DeleteFolder` in v1, bulk/wildcard deletion, or autonomous MCP recording deletion / microphone activation.
- Renaming recordings, moving recordings between folders, or editing transcripts (no Apple AppIntents exist).
