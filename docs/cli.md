# CLI Reference

The `murmurs` command provides read-only access to Apple Voice Memos from your terminal or scripts. Every subcommand except plain `show` emits UTF-8 JSON.

## Global Options

```sh
murmurs [--version] [--library PATH] [--cache PATH] [--include-deleted] <command> [args...]
```

| Option | Default | Description |
|---|---|---|
| `--version` | — | Print `murmurs <version>` and exit |
| `--library PATH` | `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings` | Apple Voice Memos Recordings directory |
| `--cache PATH` | `$MURMURS_CACHE` or `~/Library/Caches/murmurs` | SQLite FTS5 cache directory (`murmurs-index.sqlite`) |
| `--include-deleted` | `false` | Include recordings currently in Apple Voice Memos' **Recently Deleted** trash (`ZEVICTIONDATE IS NOT NULL`) |

### Environment Variables

- `MURMURS_CACHE` — Overrides the default cache directory (`~/Library/Caches/murmurs`).

---

## Subcommands

### `murmurs status`

Refreshes the SQLite FTS5 cache in a single snapshot and prints a JSON summary of the library.

```sh
murmurs status
```

### `murmurs doctor`

Runs read-only preflight diagnostics checking Python version, Full Disk Access & `CloudRecordings.db` schema compatibility, cache permissions (`0700`), optional `mcp` extra status, and Claude Code / Codex / Antigravity client setup. Exits `0` if all required checks pass, `1` otherwise.

```sh
murmurs doctor
```

### `murmurs list`

Lists memos newest-first as JSON (`{"total": N, "memos": [...]}`).

```sh
murmurs list [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--title TEXT] [--folder NAME] [--limit 25] [--offset 0]
```

- `--since` / `--until` filter against each memo's local recording date (`YYYY-MM-DD`, inclusive).
- `--title` performs a case-insensitive substring match.
- `--folder` performs a case-insensitive exact folder name match.

### `murmurs search`

Searches cached transcript paragraphs.

```sh
murmurs search <query> [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--limit 20] [--context 1]
```

- Plain query: every word must appear (word-prefix match, case-insensitive) within the same paragraph.
- Double-quoted query (`'"exact phrase"'`): matches the exact substring (case-insensitive) within a paragraph.
- `--context N`: includes `N` paragraphs before and after each matching paragraph.

### `murmurs show`

Displays one memo's metadata and transcript in plain text, JSON, Markdown (YAML frontmatter), WebVTT (`.vtt`), or SubRip (`.srt`).

```sh
murmurs show <id | id-prefix | exact title> [--start SECONDS] [--end SECONDS] [--format text|json|md|vtt|srt] [--json]
```

- `--format text` (default): prints `<title>  <recorded_at>  <id>` followed by the `[m:ss]` transcript (or `(no transcript)`).
- `--format json` (or `--json`): prints the full metadata + transcript JSON object (including `audio_path` and `speakers: "not identified"`).
- `--format md`: prints Markdown with YAML frontmatter and `[m:ss]` paragraphs.
- `--format vtt`: prints a WebVTT (`WEBVTT`) subtitle file with millisecond-accurate cues from Apple's word timings.
- `--format srt`: prints a SubRip (`.srt`) subtitle file with numbered millisecond-accurate cues.

### `murmurs export`

Writes one file per memo with a transcript into `<out>/<year>/<id>.<format>` (mode `0600` in `0700` directories) and prints counts only.

```sh
murmurs export --out ~/voice-memos [--format json|md|vtt|srt] [--since YYYY-MM-DD] [--dry-run]
```

- Supported formats (`--format`):
  - `json` (default): structured `schema: 2` JSON document
  - `md`: Markdown with YAML frontmatter (ready for Obsidian/Logseq)
  - `vtt`: WebVTT subtitles with exact millisecond cues
  - `srt`: SubRip subtitles with exact millisecond cues
- Incremental: unchanged memos are skipped (`unchanged`); non-JSON formats track signatures in `<out>/.exported.<format>.json`.
- Recordings without transcripts are recorded in `<out>/.skipped.json` so subsequent runs do not re-scan them unless the audio file changes.
- Non-destructive: memos deleted in Apple Voice Memos are never removed from `--out`.

#### Export JSON Schema (`schema: 2`)

```json
{
 "schema": 2,
 "id": "aaaaaaaa-0001",
 "title": "Roof plan",
 "recorded_at": "2026-12-06T16:15:40-06:00",
 "recorded_at_utc": "2026-12-06T22:15:40+00:00",
 "duration_s": 60.0,
 "folder": "Ideas",
 "language": "en-US",
 "words": 7,
 "speakers": "not identified",
 "text": "[0:00] The roof leaks.\n[0:08] Call the roofer Monday.",
 "audio_path": "/path/to/20261206 161540-AAAA0001.m4a",
 "signature": "2:Roof plan:4321:1733523340000000000"
}
```

### `murmurs mcp`

Starts the local stdio MCP server. Requires the optional `mcp` extra (`uv tool install "murmurs[mcp]"`).

```sh
murmurs mcp
```

---

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Domain or runtime error (`AppleLibraryUnreadable`, `AppleSchemaChanged`, `MemoNotFound`, invalid `--since` date, or missing `mcp` extra) |
| `2` | Invalid CLI arguments (`argparse`) |
