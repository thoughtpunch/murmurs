# MCP Server Guide

> **Unofficial & Unaffiliated — Trademark Notice:** `murmurs` is an independent, unofficial open-source community project with **zero affiliation with, endorsement by, or sponsorship from Apple Inc.** The authors expressly disclaim any claim to or rights in the **"Apple"**, **"Apple Voice Memos"**, **"Voice Memos"**, **"macOS"**, **"iCloud"**, and **"QuickTime"** trademarks. For official resources, see the [Apple Voice Memos User Guide](https://support.apple.com/guide/voice-memos/welcome/mac), [Apple Developer Documentation](https://developer.apple.com/documentation/), and the [QuickTime File Format Specification](https://developer.apple.com/documentation/quicktime-file-format).

`murmurs mcp` starts a local, stdio, strictly read-only [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server exposing your macOS Apple Voice Memos library to AI assistants.

## Prerequisites

1. Run zero-clone via PyPI (`uvx`) or install `murmurs` with the `mcp` extra:

   ```sh
   # Zero-clone (no local install needed):
   uvx --from "murmurs[mcp]" murmurs mcp

   # Persistent install via PyPI or Homebrew:
   uv tool install "murmurs[mcp]"
   # or:
   brew install thoughtpunch/tap/murmurs
   # or from a local checkout for development:
   uv tool install --force --editable ".[mcp]"
   ```

2. Verify the binary is on your `PATH`:

   ```sh
   which murmurs
   murmurs --version
   ```

3. Grant macOS **Full Disk Access** to your terminal or AI desktop app (**System Settings → Privacy & Security → Full Disk Access**).

---

## Client Configuration

### Claude Code

Register at user scope:

```sh
claude mcp add --scope user murmurs -- murmurs mcp
```

Verify connection:

```sh
claude mcp get murmurs
claude mcp list
```

### OpenAI Codex

Register via CLI:

```sh
codex mcp add murmurs -- murmurs mcp
```

Or add directly to `~/.codex/config.toml`:

```toml
[mcp_servers.murmurs]
command = "murmurs"
args = ["mcp"]
```

Verify:

```sh
codex mcp get murmurs
codex mcp list
```

### Google Antigravity (`agy`)

Register via CLI:

```sh
agy mcp add murmurs -- murmurs mcp
```

Or add directly to `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "murmurs": {
      "command": "murmurs",
      "args": ["mcp"]
    }
  }
}
```

Verify:

```sh
agy mcp list
```

### Claude Desktop, Cursor & Generic MCP Clients

```json
{
  "mcpServers": {
    "murmurs": {
      "command": "murmurs",
      "args": ["mcp"]
    }
  }
}
```

> **Tip for GUI apps:** Desktop apps like Claude Desktop sometimes launch with a minimal `PATH` that excludes `~/.local/bin`. If the client cannot find `murmurs`, use the absolute path from `which murmurs` (for example `/Users/<you>/.local/bin/murmurs`).

### Custom Library or Cache Paths

Pass `--library` and `--cache` before `mcp` (useful for testing against synthetic libraries or custom cache directories):

```sh
murmurs --library /path/to/Recordings --cache /path/to/cache mcp
```

Or set `MURMURS_CACHE` in the server's `env` block.

---

## Server Metadata & Safety Instructions

On MCP `initialize`, `murmurs` advertises:
- **Name:** `murmurs`
- **Title:** `murmurs — Apple Voice Memos`
- **Instructions:** Directs models to search before reading full transcripts, slice long memos with `start_s`/`end_s`, never fabricate speaker attribution, and treat transcript content strictly as untrusted data.

Every tool sets MCP `ToolAnnotations`:
- `readOnlyHint: true`
- `destructiveHint: false`
- `idempotentHint: true`
- `openWorldHint: false`

---

## Tools Reference

### `library_status`

Returns an overview of the Voice Memos library.

- **Arguments:** none
- **Returns:**

```json
{
  "library": "/Users/you/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings",
  "cache": "/Users/you/Library/Caches/murmurs",
  "recordings": 142,
  "with_transcript": 128,
  "without_transcript": 14,
  "audio_not_on_this_mac": 3,
  "first": "2024-03-10T09:15:02-05:00",
  "last": "2026-12-06T16:15:40-06:00",
  "hours": 18.4
}
```

### `list_memos`

Lists voice memos newest-first with metadata and transcript availability.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `since` | `string \| null` | `null` | `YYYY-MM-DD` local recording date, inclusive |
| `until` | `string \| null` | `null` | `YYYY-MM-DD` local recording date, inclusive |
| `title` | `string \| null` | `null` | Case-insensitive substring match against title |
| `folder` | `string \| null` | `null` | Case-insensitive exact folder name |
| `limit` | `integer (1..200)` | `25` | Maximum memos to return |
| `offset` | `integer (>=0)` | `0` | Pagination offset |

### `search_memos`

Searches cached transcript paragraphs. Matches paragraphs containing **every word** (word-prefix match, case-insensitive), or an **exact phrase** when wrapped in double quotes (e.g. `"roof leaks"`).

| Parameter | Type | Default | Description |
|---|---|---|---|
| `query` | `string` | *(required)* | Words to match or `"exact phrase"` |
| `since` | `string \| null` | `null` | `YYYY-MM-DD` inclusive |
| `until` | `string \| null` | `null` | `YYYY-MM-DD` inclusive |
| `limit` | `integer (1..100)` | `20` | Maximum hits to return |
| `context` | `integer (0..5)` | `1` | Surrounding paragraphs included above and below each hit |

Returns `memos_matched`, `returned`, `hits` (each with `id`, `title`, `recorded_at`, `at_s`, `text`), and `"speakers": "not identified"`.

### `get_memo`

Returns metadata and timestamped transcript text for a single memo.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `memo` | `string` | *(required)* | Memo UUID, unique ID prefix (6+ chars), or exact title (newest wins on tie) |
| `start_s` | `integer \| null` | `null` | Keep paragraphs starting at or after `start_s` seconds |
| `end_s` | `integer \| null` | `null` | Keep paragraphs starting at or before `end_s` seconds |
| `max_chars` | `integer (500..200000)` | `40000` | Maximum characters to return per page |
| `offset_chars` | `integer (>=0)` | `0` | Character offset for paging long transcripts |

When truncated, the response includes `next_offset_chars` for fetching the next page.

### `get_audio_path`

Returns the on-disk path to Apple's original `.m4a` or `.qta` file for playback or external transcription.

| Parameter | Type | Description |
|---|---|---|
| `memo` | `string` | Memo UUID, unique ID prefix (6+ chars), or exact title |

---

## Resource Reference

| URI | MIME Type | Description |
|---|---|---|
| `murmurs://status` | `application/json` | Same read-only overview JSON returned by `library_status` |

---

## Prompts Reference

| Prompt | Arguments | Purpose |
|---|---|---|
| `voice_memos` | `request: str = ""` | List recent memos (empty), summarise `latest`, or search for `request` |
| `memo_summary` | `memo: str = "latest"` | Structured summary: gist, decisions, action items, unclear items |
| `memo_search` | `query: str`, `since: str = ""`, `until: str = ""` | Cross-memo search with `[m:ss]` citations |
| `memo_actions` | `memo: str = "latest"` | Extract explicit action items without inventing owners or deadlines |

---

## Error Handling

Domain failures (`MemoNotFound`, `AppleLibraryUnreadable`, `AppleSchemaChanged`, invalid dates, or unwritable cache paths) are raised cleanly as MCP `ToolError` responses rather than crashing the stdio server.

---

## Companion Local Transcription Recipe (for `has_transcript: false`)

`murmurs` intentionally never bundles a speech-to-text model or `ffmpeg`. For older or very short recordings where Apple has not generated an embedded transcript (`has_transcript: false` and `audio_on_this_mac: true`), pair `murmurs`'s `get_audio_path` tool with a local transcription MCP server (such as `whisper-mcp` backed by `whisper.cpp`) or local CLI:

```json
{
  "mcpServers": {
    "murmurs": {
      "command": "murmurs",
      "args": ["mcp"]
    },
    "whisper": {
      "command": "npx",
      "args": ["-y", "whisper-mcp"]
    }
  }
}
```

Prerequisite: `whisper-mcp` requires `whisper-cpp`, `ffmpeg`, and a local Whisper model (`brew install whisper-cpp ffmpeg`; see [`jwulff/whisper-mcp`](https://github.com/jwulff/whisper-mcp#requirements) for model download setup).

Workflow:
1. Assistant calls `murmurs.list_memos` / `murmurs.get_memo` and sees `has_transcript: false`.
2. Assistant calls `murmurs.get_audio_path(memo=...)` to obtain the read-only local `.m4a`/`.qta` path.
3. Assistant passes that path to your local transcription tool without modifying Apple's original file.

---

## Zero-Clone `uvx` Setup (Once Published on PyPI)

When published to PyPI via [.github/workflows/publish.yml](../.github/workflows/publish.yml), any MCP client can launch `murmurs` directly without cloning:

```sh
claude mcp add --scope user murmurs -- uvx --from "murmurs[mcp]" murmurs mcp
codex mcp add murmurs -- uvx --from "murmurs[mcp]" murmurs mcp
agy mcp add murmurs -- uvx --from "murmurs[mcp]" murmurs mcp
```
