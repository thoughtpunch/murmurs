# Roadmap

This roadmap outlines the planned evolution of **murmurs**. All milestones adhere to our core invariants: **strictly read-only** access to Apple's library, **zero required dependencies** in core, **100% synthetic tests**, and **honest transcripts** without fabricated speaker attribution.

---

## v0.1.0 — Public Launch *(Current)*

- Read-only `CloudRecordings.db` access via SQLite `mode=ro` + Online Backup API snapshot
- On-device transcript extraction for both `.m4a` (ISO-BMFF `tsrp` box seek) and `.qta` (QuickTime metadata fallback)
- Incremental local JSON cache (`0600` files / `0700` dirs) with `.skipped.json` optimization
- Zero-dependency Python 3.10+ library (`Store`, `read_recordings`, `extract`, `words_from_payload`, `paragraphs`)
- CLI (`status`, `list`, `search`, `show`, `export`, `mcp`, `--version`)
- Read-only stdio MCP server (`murmurs[mcp]`) with:
  - 5 annotated tools (`readOnlyHint=True`, `destructiveHint=False`, `idempotentHint=True`, `openWorldHint=False`)
  - `murmurs://status` read-only resource
  - 4 built-in MCP prompts (`voice_memos`, `memo_summary`, `memo_search`, `memo_actions`)
- 4 slash commands (`/voice-memos`, `/memo-summary`, `/memo-search`, `/memo-actions`) and portable `apple-voice-memos` Agent Skill
- Multi-agent installer (`install.sh`) supporting **Claude Code**, **OpenAI Codex**, and **Google Antigravity (`agy`)**
- 100% statement and branch test coverage, GitHub Actions CI, and monthly Dependabot updates

---

## v0.2.0 — FTS5 Search, Native `.qta` Seeking, SRT/VTT/MD Export & Diagnostics *(Current)*

- Exclude Apple Voice Memos **Recently Deleted** (`ZEVICTIONDATE IS NOT NULL`) by default + `ZCUSTOMLABELFORSORTING` title fallback
- Native QuickTime `meta → keys + ilst → data` box-seeking for `.qta` (`com.apple.VoiceMemos.tsrp`) without scanning audio bytes
- Single-snapshot stdlib SQLite FTS5 cache (`<cache>/murmurs-index.sqlite`, `0600`) for sub-millisecond search
- Full **Markdown** (YAML frontmatter), **WebVTT** (`.vtt`), and **SubRip** (`.srt`) export in both `murmurs export --format` and `murmurs show --format`
- **`murmurs doctor`** read-only preflight diagnostic command
- PyPI Trusted Publishing workflow (`.github/workflows/publish.yml`) enabling zero-clone `uvx --from "murmurs[mcp]" murmurs mcp`
- Companion local transcription recipe (`get_audio_path` + `whisper-mcp`) in `docs/mcp.md`

---

## v0.3.0 — MCP Resource Templates & Sync Workflows

- **MCP resource templates**:
  - `murmurs://memos/recent` — recent memo list
  - `murmurs://memo/{id}` — direct read-only transcript resource
- **Folder & language breakdown** in `murmurs status` / `library_status`
- **Incremental `murmurs watch`** or launchd-friendly sync mode for keeping a local Markdown/JSON/SRT archive automatically up to date

---

## v0.4.0 — Ecosystem Bridges & Schema Longevity

- **Vault export recipes** (Obsidian, Logseq, plain Markdown folders) using exported JSON/Markdown
- **Optional external transcription workflow docs** for recordings with `has_transcript: false` using `get_audio_path` + local Whisper / Apple Speech / Parakeet tools (strictly opt-in, outside core)
- **macOS release tracking** for `CloudRecordings.db` Core Data schema updates across future macOS versions

---

## Explicit Non-Goals

These are intentionally out of scope for `murmurs`:

- **Writing to Apple's library.** Renaming, deleting, organizing folders, or editing recordings belongs in Apple's Voice Memos app.
- **Cloud uploads or telemetry.** No audio or transcript text will ever be transmitted over the network by `murmurs`.
- **Mandatory third-party core dependencies.** Core `murmurs` remains Python standard library only.
- **Fabricated speaker diarization.** Apple's built-in transcripts do not identify speakers; `murmurs` will never guess who spoke.

---

Have an idea that fits these principles? Open a [Feature Request](https://github.com/thoughtpunch/murmurs/issues/new?template=feature_request.md).
