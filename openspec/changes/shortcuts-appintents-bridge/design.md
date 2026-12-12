# Design: `shortcuts-appintents-bridge`

## Context

`VoiceMemos.app` 3.2 exposes 10 discoverable AppIntents via Shortcuts. Running them via `/usr/bin/shortcuts` delegates Core Data and CloudKit sync to Apple's own process, avoiding direct DB corruption—but introduces four critical safety hazards:
1. `DeleteRecording` accepts an **array** of `RCRecordingEntity`, and `RCRecordingEntityStringQuery` has `parameters: []` with app-defined title matching (potentially substring/case-insensitive), creating multi-delete risk.
2. Apple's Voice Memos User Guide documents that deleting a folder moves all contained recordings to Recently Deleted, and users can set *Clear Deleted* to **Immediately** (no guaranteed 30-day recovery).
3. MCP `ToolAnnotations` are advisory hints, and an agent that can call both `prepare_delete` and `confirm_delete` can approve its own destructive actions.
4. `shortcuts list` / `--show-identifiers` identifies a Shortcut by name/UUID but does not cryptographically attest its editable action graph.

## Goals / Non-Goals

### Goals
- Package strictly as a **separate distribution/repository (`thoughtpunch/murmurs-shortcuts`)** so `thoughtpunch/murmurs` keeps zero mutating binaries and preserves `ROADMAP.md` and `AGENTS.md` Rule #3.
- Prevent autonomous AI agents from self-approving destructive deletion or silently activating the microphone.
- Enforce defense-in-depth target verification in **both** Python (against `CloudRecordings.db` `include_deleted=True` + raw rows) and inside the Apple Shortcut itself (`Count == 1`, exact `name`, exact `creationDate`).
- Handle timeout and asynchronous Core Data persistence safely (`outcome_unknown`, no automatic retry).

### Non-Goals
- Exposing `DeleteRecording`, `DeleteFolder`, or `RecordVoiceMemoIntent` as autonomous single-agent MCP tools.
- Exposing `DeleteFolder` in v1 (no read API for `ZFOLDER`, and Apple cascades deletion to contained recordings).
- Invoking hidden `isDiscoverable: false` AppIntents (`RCImportRecording`, `RCCombineRecordings`).

## Decisions

### Decision 1: Separate Distribution (`thoughtpunch/murmurs-shortcuts`)
- Because PEP 621 `[project.scripts]` cannot be made conditional on optional extras, `murmurs-shortcuts` MUST be a separate PyPI package/repo that depends on `murmurs` solely as a read-only library.
- Invokes `/usr/bin/shortcuts` strictly via `subprocess.run(["/usr/bin/shortcuts", "run", shortcut_id_or_name, "--input-path", tmp_path], shell=False, timeout=30)` using a `0600` UTF-8 temp file deleted in `finally`, rejecting NUL bytes, control chars, or inputs > 128 chars.

### Decision 2: Narrow Action Matrix & Honest MCP Annotations

| Action | Apple AppIntent | CLI | MCP (`murmurs-shortcuts mcp`) | Honest MCP Annotations |
| --- | --- | :---: | :---: | --- |
| `create-folder` | `CreateFolder` (`name?`) | Yes | Yes | `read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True` |
| `open-folder`, `select-recording`, `search-ui`, `playback` | `OpenFolder`, `SelectRecording`, `SearchRecordings`, `PlaybackVoiceMemoIntent` | Yes | Optional | `read_only_hint=False` *(mutates foreground UI/playback)*, `destructive_hint=False, open_world_hint=True` |
| `record-start`, `record-stop` | `RecordVoiceMemoIntent`, `StopRecording` | **CLI-only** | **Excluded** *(mic privacy)* | N/A |
| `delete-recording` *(held behind Spike S1b)* | `DeleteRecording` | **Interactive TTY / Native OS dialog only** | **Excluded** *(unless host provides verified out-of-band human confirmation)* | N/A *(if ever enabled with out-of-band UI: `destructive_hint=True, open_world_hint=True`)* |
| `delete-folder` | `DeleteFolder` | **Excluded v1** | **Excluded v1** | N/A |

### Decision 3: Defense-in-Depth Target Verification (Python + In-Shortcut)
Because a pre-flight SQLite snapshot and a subsequent Shortcuts invocation run in separate processes without atomic UUID binding, `delete-recording` (held behind Spike S1b) enforces **two independent layers**:

1. **Layer 1 — Python Pre-Flight Guard (explicit `library` path required in tests; never silently defaults to personal library in mocks):**
   - Queries `read_recordings(library, include_deleted=True)` (requiring `ZEVICTIONDATE` column support so deletion state is observable) AND checks raw `ZCLOUDRECORDING` rows that `rows_from_db()` skips (`library.py`) so skipped rows cannot hide a title collision.
   - Uses actual `Recording` fields (`id`, `title` following real precedence `ZENCRYPTEDTITLE or ZCUSTOMLABEL or ZCUSTOMLABELFORSORTING or "Untitled"`, `recorded_at`, `duration_s`, `deleted_at`).
   - Aborts immediately if: (a) target ID is missing, (b) target already has `deleted_at is not None`, (c) title is blank or `"Untitled"`, or (d) **any** other row (active, recently deleted, or skipped) has a case-folded **substring overlap** (`a in b or b in a`) with the target title.
2. **Layer 2 — In-Shortcut Blueprint Verification:**
   - The `Murmurs: Delete Recording` Shortcut blueprint receives JSON `{title, creation_date_iso}` and runs:
     1. Find recordings matching `title`
     2. **If Count of found recordings != 1 → Stop Shortcut (error)**
     3. **If Item's Name != exact `title` → Stop Shortcut (error)**
     4. **If Item's Creation Date != expected `creation_date_iso` (within ±1s) → Stop Shortcut (error)**
     5. Only then invoke `DeleteRecording` on that single verified entity.

### Decision 4: Genuine Out-of-Band Human Confirmation (No Self-Approvable Tokens)
- **CLI:** `murmurs-shortcuts delete-recording <id>` previews `(id, title, recorded_at, duration_s, folder)` and requires an **interactive TTY** (`sys.stdin.isatty()`) where the human manually types the exact confirmation string (e.g., `DELETE <id[:8]>`)—refusing piped stdin or non-interactive agent shell runs! (Optionally supports a native macOS modal confirmation dialog outside the agent's stdin/stdout stream.)
- **MCP:** `DeleteRecording` is **not exposed over MCP** unless the MCP client/host provides a verified out-of-band human confirmation mechanism bound to `(action, recording_id, title, recorded_at)` that the agent cannot invoke or forge itself. Fail closed when unavailable.

### Decision 5: Timeout, Unknown Outcome, and Shortcut Trust Model
- **Timeout (`30s`) does not cancel a running Shortcut:** If `/usr/bin/shortcuts` times out, the companion MUST report `status="outcome_unknown"`, poll a fresh `include_deleted=True` snapshot up to a bounded verification deadline (e.g., 10s), report whether `deleted_at` transitioned, and **prohibit automatic retry**.
- **Shortcut binding & trust model:** `murmurs-shortcuts doctor` uses `/usr/bin/shortcuts list --show-identifiers` to bind approved Shortcuts by identifier where configured, and explicitly documents that Shortcut action graphs are user-editable operator-trusted workflows (not cryptographically attested by macOS).

## Risks / Trade-offs

| Risk | Mitigation |
| --- | --- |
| TOCTOU race between Python pre-flight and Shortcuts execution | In-Shortcut `Count == 1` + exact `name` + `creationDate` guard catches post-preflight changes before `DeleteRecording` fires. |
| User configured Voice Memos *Clear Deleted = Immediately* | Never promise 30-day recovery in prompts/docs; warn explicitly that deletion may be permanent immediately. |
| Shortcut edited by user/malware to do something unexpected | Bind by Shortcut identifier (`--show-identifiers`), document operator-trust boundary, and keep `DeleteRecording` / mic capture out of autonomous MCP. |
