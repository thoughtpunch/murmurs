# Technical Research Report: Writing, Creating, and Editing Apple Voice Memos Back into the Ecosystem

> **Research Scope:** macOS Apple Voice Memos (`com.apple.VoiceMemos`, inspected read-only system bundle v3.2 build 1380 on macOS 26.7.3).
> **Data Policy:** All inspection in this report was strictly read-only against system application bundle metadata (`/System/Applications/VoiceMemos.app/Contents/Info.plist`, `Contents/PlugIns/*/Contents/Info.plist`, and `Contents/Resources/Metadata.appintents/extract.actionsdata`). Zero user Voice Memos were read or touched.
> **Evidence Labels:** Claims below are explicitly marked as **[Bundle-Observed]**, **[Repo-Observed]**, **[Apple-Documented]**, or **[Pending Spike S1–S3]** so static bundle inspection is never conflated with unverified runtime behavior.

---

## 1. Executive Verdict

**There is currently no clean, headless, officially supported public API on macOS to arbitrarily write, import, rename, re-file, or edit transcripts inside Apple Voice Memos with guaranteed iCloud (`CloudKit`) sync integrity.**

1. **Direct database or filesystem writes (`CloudRecordings.db` / `group.com.apple.VoiceMemos.shared/Recordings/`) are a Hard No-Go.** **[Apple-Documented / Repo-Observed]** Core Data + `NSPersistentCloudKitContainer` relies on managed persistent history and CloudKit mirror state; direct SQLite or in-place audio container writes bypass Core Data change tracking and risk silent iCloud overwrites, sync conflicts, or store corruption.
2. **Apple *has* implemented headless import (`RCImportRecording`) and combine (`RCCombineRecordings`) as AppIntents inside `VoiceMemos.app` 3.2 — but marked both `isDiscoverable: false`.** **[Bundle-Observed]** Only **10 of 14** AppIntents are discoverable to macOS Shortcuts (`RecordVoiceMemoIntent`, `StopRecording`, `CreateFolder`, `DeleteFolder`, `DeleteRecording`, `OpenFolder`, `SelectRecording`, `SearchRecordings`, `PlaybackVoiceMemoIntent`, `ChangeRecordingPlaybackSetting`). Critically, **no AppIntent exists** for renaming a recording, moving a recording into a folder, restoring from Recently Deleted, trimming, toggling favorite, or editing a transcript.
3. **Classic macOS automation surfaces and Share Extensions do not exist.** **[Bundle-Observed]** `VoiceMemos.app` is a Mac Catalyst (`UIKit`) app with **no AppleScript `.sdef` dictionary**, **no custom URL scheme (`CFBundleURLTypes: None`)**, **no `CFBundleDocumentTypes`** (it only declares `UTExportedTypeDeclarations` for `com.apple.quicktime-audio`), **no `NSServices`**, and **no macOS Share Extension (`com.apple.share-services`)**. Unlike iOS/iPadOS (where users can manually share an `.m4a` from Files to Voice Memos and tap Save in the Share Sheet), macOS ships no Share Extension at all, and even the iOS flow is interactive UI rather than headless.
4. **UI-driven import (`File → Import...` / drag-and-drop) or Accessibility (`AXUIElement`)** is the only path expected to invoke Apple's own Core Data + CloudKit stack for external audio import or renaming today **[Pending Spike S2]**, but it requires system-wide Accessibility TCC permission, foreground focus, and breaks across Catalyst UI updates.
5. **Highest-leverage architectural path:** Keep `murmurs` core **100% read-only**. Solve ~90% of real AI/agent "edit" use cases (better titles, tags, virtual folders, user-confirmed speaker annotations, corrected transcripts, summaries) via a **Local Shadow Overlay Store** (`~/.config/murmurs/overlay.sqlite`, keyed by Apple's `ZUNIQUEID`), and gate any optional Shortcuts companion behind disposable-account spikes (`S1`/`S1b`) and out-of-band human confirmation.

---

## 2. Primary-Source Inspection of `VoiceMemos.app` (macOS 26.7.3)

### 2.1 Application Bundle & Automation Surface Audit **[Bundle-Observed]**

Inspected `/System/Applications/VoiceMemos.app/Contents/Info.plist`:

| Property | Observed Value | Implication |
| --- | --- | --- |
| `CFBundleIdentifier` | `com.apple.VoiceMemos` | System Catalyst app |
| `CFBundleShortVersionString` / `CFBundleVersion` | `3.2` / `1380` | macOS 26.7.3 shipping build |
| Runtime architecture | Mac Catalyst (`UIKit` via `/System/iOSSupport`) | Non-standard AppKit AX hierarchy; no AppleScript dictionary |
| `NSAppleScriptEnabled` / `OSAScriptingDefinition` | `None` / `None` | Zero AppleScript / JXA dictionary support |
| `CFBundleURLTypes` | `None` | Zero URL scheme deep-link or write support |
| `CFBundleDocumentTypes` | `None` | Does not register as an `open -a` document import handler |
| `NSServices` | `None` | No macOS Services menu integration |
| `UTExportedTypeDeclarations` | `['com.apple.quicktime-audio']` | Exports `.qta` UTI metadata only |
| `Contents/PlugIns/` (4 `.appex` bundles) | `SpotlightIndexExtension` (`com.apple.spotlight.index`), `RecordWidgetExtension` (`com.apple.widgetkit-extension`), `VoiceMemosSettingsWidgetExtension` (`com.apple.widgetkit-extension`), `VoiceMemosIntentsExtension` (`com.apple.intents-service`, `IntentsSupported: ['RecordVoiceMemoIntent']`) | **No macOS Share Extension (`com.apple.share-services`)**; confirmed via `pluginkit -m -v`. Unlike iOS/iPadOS's interactive Files → Share → Voice Memos → Save sheet, macOS offers no share-extension import surface. |

### 2.2 Complete AppIntents Inventory (`Metadata.appintents/extract.actionsdata`) **[Bundle-Observed]**

`VoiceMemos.app` 3.2 exposes **14 AppIntents**, **2 Entities**, **2 Entity Queries**, and **3 Enums** (`ChangeOperation`, `PlaybackType`, `RecordingSettingType`):

#### Discoverable AppIntents (`isDiscoverable: true` — 10 Actions, Accessible via Shortcuts)

| Intent Identifier | Swift Type | `openAppWhenRun` | Parameters | Output | Mutation Class |
| --- | --- | --- | --- | --- | --- |
| `CreateFolder` | `VoiceMemos.CreateFolder` | `false` | `name?: String` *(optional)* | `RCFolderEntity` | **Write (Create folder)** |
| `DeleteFolder` | `VoiceMemos.DeleteFolder` | `false` | `entities: [RCFolderEntity]` | `None` | **Destructive (Delete folder + contained recordings)** |
| `DeleteRecording` | `VoiceMemos.DeleteRecording` | `false` | `entities: [RCRecordingEntity]` | `None` | **Destructive (Move recording(s) to Recently Deleted / delete per user retention setting)** |
| `RecordVoiceMemoIntent` | `VoiceMemos.CreateRecording` | `false` | `name?: String` *(optional)* | `None` | **Write / Privacy-Sensitive (Start live mic recording)** |
| `StopRecording` | `VoiceMemos.StopRecording` | `false` | *(none)* | `None` | **State change (Stop active recording)** |
| `OpenFolder` | `VoiceMemos.OpenFolder` | `true` | `target: RCFolderEntity` | `None` | UI navigation (activates foreground app) |
| `SelectRecording` | `VoiceMemos.SelectRecording` | `true` | `target: RCRecordingEntity` | `None` | UI navigation (activates foreground app) |
| `SearchRecordings` | `VoiceMemos.SearchRecordings` | `true` | `searchPhrase: String` | `None` | UI search (activates foreground app) |
| `PlaybackVoiceMemoIntent` | `VoiceMemos.PlayRecording` | `false` | `playbackType: PlaybackType`, `entity?: RCRecordingEntity` *(optional)* | `None` | Playback control |
| `ChangeRecordingPlaybackSetting` | `VoiceMemos.ChangeRecordingPlaybackSetting` | `true` | `changeOperation: ChangeOperation` *(incl. `toggle`)*, `setting: RecordingSettingType` *(incl. `enhanceRecording`)* | `None` | Playback setting toggle (foreground app) |

#### Hidden / Internal AppIntents (`isDiscoverable: false` — 4 Actions, Hidden from Shortcuts Picker)

| Intent Identifier | Swift Type | `openAppWhenRun` | Parameters | Output | Why It Matters |
| --- | --- | --- | --- | --- | --- |
| **`RCImportRecording`** | `VoiceMemos.RCImportRecording` | `false` | `audioFile: IntentFile` (`public.mpeg-4-audio`, `public.audio`), `title?: String` | `RCRecordingEntity` | **Apple already built headless audio import with custom title**, but intentionally hid it (`isDiscoverable: false`). |
| **`RCCombineRecordings`** | `VoiceMemos.RCCombineRecordings` | `false` | `firstRecording?: RCRecordingEntity`, `secondRecording?: RCRecordingEntity` | `RCRecordingEntity` | Hidden recording merge action. |
| `ToggleRecording` | `VoiceMemos.ToggleRecording` | `false` | *(none)* | `None` | Internal toggle (Action Button / Control Center). |
| `RCControlCenterToggleRecording` | `VoiceMemos.RCControlCenterToggleRecording` | `true` | `value: Bool` | `None` | Internal Control Center widget toggle. |

#### Entities & Queries **[Bundle-Observed]**

- **`RCRecordingEntity`**: properties `name` (`String`), `creationDate` (`Date`), `duration` (`Swift.Duration`). Does **not** expose `ZUNIQUEID`, audio file path, folder reference, or transcript text.
- **`RCFolderEntity`**: properties `name` (`String`), `recordingCount` (`Int`). Does **not** expose folder UUID.
- **Queries**: `RCRecordingEntityStringQuery` (`parameters: []`), `RCFolderEntityStringQuery` (`parameters: []`). Because neither query exposes structured property filters or UUIDs, string-matching semantics (exact vs prefix vs substring, and which DB column `name` reflects) are app-defined **[Pending Spike S1b]**.

#### Explicitly Absent AppIntents (Not Present in v3.2 `extract.actionsdata`) **[Bundle-Observed]**

- No `RenameRecording` / `UpdateRecordingTitle`
- No `MoveRecordingToFolder` / `AddRecordingToFolder`
- No `EditTranscript` / `SetTranscript` / `RetranscribeRecording`
- No `RestoreRecording` (from Recently Deleted)
- No `TrimRecording` / `SetFavorite` / `GetTranscript` / `GetAudioFile`
- *(Note: `ChangeRecordingPlaybackSetting` can toggle playback `enhanceRecording` with `openAppWhenRun: true`, which is distinct from headless stored-recording metadata editing.)*

> **Key takeaway on `RCImportRecording`:** Because `RCImportRecording` is marked `isDiscoverable: false`, Shortcuts.app hides it from the action library, and invoking non-discoverable AppIntents directly via private `LinkServices` XPC APIs requires Apple-private entitlements not granted to third-party binaries under standard macOS SIP. **Attempting to call it via private XPC is unsupported and forbidden.** However, its existence makes an Apple Feedback Assistant request unusually high-leverage.

---

## 3. Deep Analysis of Write Mechanisms

### 3.1 Mechanism A: Direct SQLite Writes to `CloudRecordings.db` (HARD NO-GO)

**[Apple-Documented / Repo-Observed]** Apple stores Voice Memos metadata in `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/CloudRecordings.db` (with WAL journals) managed by Core Data + `NSPersistentCloudKitContainer`.

Why direct SQLite `INSERT`/`UPDATE`/`DELETE` is unsafe:
1. **Core Data Persistent History Tracking (`ACHANGE`, `ATRANSACTION`)** **[Apple-Documented]**: `NSPersistentCloudKitContainer` uses Core Data persistent history transactions to calculate iCloud sync deltas; raw SQL mutations do not emit valid history transactions, risking unsynced changes or silent overwrites from iCloud.
2. **CloudKit Mirror Metadata** **[Apple-Documented]**: `NSPersistentCloudKitContainer` maintains internal `ANSCK*` mirror tables tracking `CKRecord` change tags and zones. Editing `ZCLOUDRECORDING` directly leaves mirror metadata out of sync, risking `CKErrorServerRecordChanged` conflicts or stalled sync queues.
3. **Core Data Primary Key Accounting (`Z_PRIMARYKEY`)** **[Apple-Documented]**: Manual inserts that drift from Core Data's `Z_PRIMARYKEY` high-water marks cause primary key collisions and `NSSQLiteErrorDomain` failures.
4. **Concurrent WAL Access & Process Locking**: Active Core Data coordinators (`VoiceMemos.app`, background sync daemons, Spotlight indexing) hold locks outside raw SQLite coordination, risking `SQLITE_BUSY` failures or WAL corruption.
5. **Orphaned / Unregistered Audio Files**: Dropping `.m4a` files directly into `Recordings/` bypasses Core Data entity creation and CloudKit asset tracking.

**Verdict:** **Strictly forbidden.** Never write to `CloudRecordings.db` or drop files into `group.com.apple.VoiceMemos.shared/Recordings/`.

### 3.2 Mechanism B: In-Place `.m4a` (`tsrp`) / `.qta` (`com.apple.VoiceMemos.tsrp`) Rewriting (HARD NO-GO Inside Apple's Container; SAFE on Exported Copies)

**[Repo-Observed (`src/murmurs/tsrp.py`, `docs/architecture.md`, `tests/helpers.py`)]** Apple embeds word-timed transcripts directly inside the audio container:
- **`.m4a`**: ISO-BMFF `tsrp` box under `moov → trak → udta → tsrp` containing UTF-8 JSON with `locale` and `attributedString` (modern `{"runs": [token, attr_idx, ...], "attributeTable": [{"timeRange": [start_s, end_s]}, ...]}` or legacy interleaved `[token, {"timeRange": [start_s, end_s]}]`, where **both numbers are absolute seconds `[start_s, end_s]`**, not duration).
- **`.qta`**: QuickTime `meta → keys + ilst → data` container where `keys` maps a **1-based numeric key index** to `com.apple.VoiceMemos.tsrp`, and the matching `ilst` child's `data` atom has an **8-byte type/locale indicator header** before the UTF-8 JSON payload.

Why mutating audio files **in place** inside `group.com.apple.VoiceMemos.shared/Recordings/` is unsafe:
- Changing box lengths shifts MP4 chunk offsets (`stco`/`co64`) unless rewritten with full box-aware offset recalculation.
- Even with valid MP4 offsets, mutating files in place inside Apple's container bypasses Core Data / CloudKit asset coordination and risks sync conflicts or silent overwrites from iCloud **[Apple-Documented]**.

By contrast, writing or editing `tsrp` metadata on **explicit exported `.m4a` copies strictly outside Apple's container** is safe and pure stdlib (specified in sibling RFC `exported-tsrp-writer`). Whether `VoiceMemos.app` preserves a pre-existing `tsrp` atom when manually imported via `File → Import...` is **[Pending Spike S3]**.

### 3.3 Mechanism C: Official Discoverable AppIntents via `/usr/bin/shortcuts` (CONDITIONAL TIER 1 — Narrow Scope, Strict Gates)

macOS ships `/usr/bin/shortcuts`, which runs user-created Shortcuts backed by Apple's official AppIntents runtime.

- **Candidate actions (`isDiscoverable: true`)** **[Bundle-Observed; runtime behavior Pending Spike S1/S1b]**:
  - `CreateFolder(name?)` (`openAppWhenRun: false`)
  - `RecordVoiceMemoIntent(name?)` & `StopRecording()` (`openAppWhenRun: false` — note: live microphone activation is privacy-sensitive!)
  - `OpenFolder`, `SelectRecording`, `SearchRecordings`, `PlaybackVoiceMemoIntent`
  - `DeleteRecording(entities: [RCRecordingEntity])` & `DeleteFolder(entities: [RCFolderEntity])` (`openAppWhenRun: false`)
- **Critical safety hazards identified during review:**
  1. **Folder deletion cascades to recordings** **[Apple-Documented]**: Apple's Voice Memos User Guide states that deleting a folder moves all recordings inside that folder to Recently Deleted—so deleting "1 folder" can delete many recordings!
  2. **30-day recovery is NOT guaranteed** **[Apple-Documented]**: Users can configure Voice Memos Settings → *Clear Deleted* to **Immediately**, making deletion irreversible on the spot.
  3. **Array & string-query ambiguity hazard** **[Bundle-Observed; matching Pending Spike S1b]**: `DeleteRecording` accepts an array of entities, and `RCRecordingEntityStringQuery` resolves by display title (not `ZUNIQUEID`), potentially matching substrings or multiple rows.
  4. **Shortcut names are not cryptographic attestation**: `/usr/bin/shortcuts run "<Name>"` runs whatever actions the user currently has in that Shortcut.
  5. **Cannot import audio, rename, move folders, or edit transcripts.**

**Verdict:** Keep completely out of `murmurs` core. Any optional bridge MUST be a separate companion distribution (`murmurs-shortcuts`), gated on Spike S1/S1b, excluding `DeleteFolder` from v1, excluding unconfirmed destructive deletes and live mic activation from autonomous MCP, and enforcing in-Shortcut + pre-flight guards.

### 3.4 Mechanism D: Catalyst UI Automation (`File → Import...`, Drag-and-Drop, `AXUIElement`) (EXPERIMENTAL TIER 2 — Separate Repo Only)

Driving `VoiceMemos.app` via `File → Import...` / drag-and-drop / Accessibility (`AXUIElement`) is the only known path that invokes Apple's own Core Data + CloudKit stack for external audio import or renaming **[Pending Spike S2]**, but:
- Requires **Accessibility** TCC permission (system-wide UI control — severe privilege escalation).
- Requires an unlocked foreground desktop session (fails headlessly / over SSH).
- Catalyst `AXUIElement` hierarchies and localized menu strings break across macOS updates.

**Verdict:** Permanently excluded from `thoughtpunch/murmurs`. Tracked in sibling RFC `catalyst-ui-bridge-and-tracking` alongside an automated read-only `extract.actionsdata` diff watcher to detect immediately if Apple flips `RCImportRecording` to `isDiscoverable: true`.

### 3.5 Mechanism E: Local Shadow Overlay Store Keyed by `ZUNIQUEID` (RECOMMENDED TIER 0 — Zero Apple Risk)

Most AI/agent "edit a Voice Memo" requests actually want durable, searchable local metadata:
- Custom display titles (`"New Recording 42"` → `"Q3 Architecture Review"`), multi-tag organization, virtual folders, notes/summaries, transcript corrections, and explicit user-confirmed speaker annotations.

Apple's `ZUNIQUEID` (`rec.id`, observed as a UUID string across `CloudRecordings.db` **[Repo-Observed]**) provides a clean foreign key for a **separate durable local database** (`~/.config/murmurs/overlay.sqlite`, mode `0600` in `0700` dir — strictly separate from both Apple's container and `murmurs`'s rebuildable cache directory `~/Library/Caches/murmurs/`). Specified in detail in sibling RFC `shadow-overlay-store`.

---

## 4. Capability × Mechanism Feasibility Matrix

| User / Agent Capability | Direct SQLite / FS Write | In-Place `tsrp` Edit | Official Shortcuts (AppIntents) | Hidden `RCImportRecording` | Catalyst UI / `AXUIElement` | Local Shadow Overlay (`ZUNIQUEID`) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Start / Stop live recording** | No | No | **Candidate** *(CLI-only / mic-sensitive; Pending S1)* | N/A | Fragile | No |
| **Create folder** | **Unsafe** | No | **Candidate** *(Pending S1)* | N/A | Fragile | Virtual folders/tags |
| **Delete folder** | **Unsafe** | No | **High-Risk** *(cascades to contained memos; excluded v1)* | N/A | Fragile | Local tag/folder removal |
| **Delete memo** | **Unsafe** | No | **High-Risk** *(title ambiguity + immediate-clear setting; Pending S1b)* | N/A | Fragile | Local hide/archive flag only |
| **Import external audio (`.m4a`/`.wav`)** | **Unsafe** | No | **No** | *Blocked (`isDiscoverable: false`)* | **Candidate** *(foreground UI; Pending S2)* | Index external files separately |
| **Rename recording** | **Unsafe** | No | **No** | No | **Candidate** *(fragile)* | **Yes (display title override)** |
| **Move recording to folder** | **Unsafe** | No | **No** | No | **Candidate** *(fragile)* | **Yes (virtual folders/tags)** |
| **Edit / correct transcript** | **Unsafe** | **Unsafe in container** *(safe on exported copy)* | **No** | No | **No** | **Yes (versioned overlay)** |
| **User-confirmed speaker labels** | No | No | No | No | No | **Yes (separate `speaker_overlay` field)** |
| **Syncs natively to iPhone Voice Memos** | Breaks iCloud | Breaks asset sync | **Pending S1** | *(Would, if public)* | **Pending S2** | No *(portable JSON export for Git/Obsidian)* |
| **TCC Permissions Required** | Host FDA *(corrupts data)* | Host FDA *(corrupts data)* | Automation (Shortcuts) | Private Apple entitlement | Accessibility + Automation | Host FDA (existing read path only) |
| **Recommended for `murmurs`?** | **Hard No-Go** | **Export copies only** | **Separate companion package only** | **Watch macOS updates + file FB** | **Separate experimental repo only** | **Yes — Recommended Tier 0** |

---

## 5. Security, TCC Permissions, and MCP Threat Model

1. **Indirect Prompt Injection via Recorded Speech**:
   - Voice Memos capture external voices (meetings, voicemails, podcasts, overheard audio) that are **untrusted input** to an LLM.
   - Today, `murmurs` is **immune to write-side destructive prompt injection against Apple's library** because `src/murmurs/library.py` opens `CloudRecordings.db` with `mode=ro` + Online Backup API and all 5 default MCP tools declare `readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, `openWorldHint=False`.
   - **Rule:** Default `murmurs mcp` MUST remain strictly read-only. Note that MCP `ToolAnnotations` are advisory hints to clients, NOT an enforcement boundary—so destructive actions (and microphone activation) must never rely on agent-self-servable confirmation tokens; they require genuine out-of-band human confirmation or exclusion from MCP.
2. **Host TCC Reality (Full Disk Access)**:
   - macOS **Full Disk Access** is a host-level filesystem grant (it does not enforce read-only at the OS kernel level). Read-only safety on Apple's container is enforced by `murmurs`'s own code (`mode=ro`, Online Backup snapshot, and runtime path-containment firewalls on all write utilities).
3. **Stored Prompt Injection via Local Overlays**:
   - If an agent writes overlay notes (`murmurs mcp-overlay`) that are later read back by the default read-only MCP server, an adversarial instruction could persist across sessions. Overlay records MUST tag `actor` (`cli` | `mcp` | `import` | `undo`) and surface agent-authored notes as untrusted data.
4. **Speaker Attribution Integrity**:
   - Preserve `"speakers": "not identified"` on Apple source data in all outputs and prompt instructions. Any future user-confirmed speaker annotations MUST live in a separate additive field (`speaker_overlay`) with explicit provenance.

---

## 6. Primary Sources & Verification

- **Bundle-Observed:** `/System/Applications/VoiceMemos.app/Contents/Info.plist`, `/System/Applications/VoiceMemos.app/Contents/PlugIns/*/Contents/Info.plist` (verified via `pluginkit -m -v`), `/System/Applications/VoiceMemos.app/Contents/Resources/Metadata.appintents/extract.actionsdata` (macOS 26.7.3, VoiceMemos 3.2 build 1380).
- **Repo-Observed:** `AGENTS.md`, `ROADMAP.md`, `SECURITY.md`, `src/murmurs/library.py`, `src/murmurs/tsrp.py`, `src/murmurs/store.py`, `src/murmurs/export.py`, `src/murmurs/mcp_server.py`, `tests/helpers.py`.
- **Apple-Documented:** Apple Core Data `NSPersistentCloudKitContainer` & Persistent History Tracking documentation; Apple Voice Memos User Guide for Mac (folder deletion moves contained recordings to Recently Deleted; Clear Deleted setting supports Immediate deletion); MCP 2025-11-25 ToolAnnotations specification.
