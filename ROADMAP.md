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

## v0.2.0 — Packaging, Diagnostics & Export Formats

- **PyPI release** enabling zero-clone `uvx --from "murmurs[mcp]" murmurs mcp` and `pip install murmurs`
- **`murmurs doctor`** diagnostic subcommand to verify Full Disk Access, Apple library path, cache permissions, Python/MCP extra status, and installed agent integrations
- **Additional export formats** for `murmurs export --format`: Markdown (`.md` with YAML frontmatter), WebVTT (`.vtt`), and SubRip (`.srt`)
- **Folder & language breakdown** in `murmurs status` / `library_status`

---

## v0.3.0 — Fast Stdlib Full-Text Search & MCP Resources

- **Optional SQLite FTS5 cache index** (using Python's built-in `sqlite3`, preserving zero core dependencies) for instant BM25-ranked search, boolean queries, and snippet highlighting across libraries with thousands of recordings
- **MCP resource templates**:
  - `murmurs://memos/recent` — recent memo list
  - `murmurs://memo/{id}` — direct read-only transcript resource
- **Incremental `murmurs watch`** or launchd-friendly sync mode for keeping a local Markdown/JSON archive automatically up to date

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
