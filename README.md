# murmurs

Read, search and export your **Apple Voice Memos** and the transcripts Apple already made for
them. A Python library, a command line tool and an MCP server for AI assistants.

- **No transcription.** Apple transcribes recordings on the device and stores the text inside
  each audio file. murmurs reads it. Nothing is uploaded and no model runs.
- **Read-only.** The Voice Memos library is never written.
- **No dependencies.** Standard library only. The MCP server is an optional extra.
- macOS, Python 3.10+. Handles both `.m4a` and the newer `.qta` recordings.

## Install

```sh
git clone https://github.com/thoughtpunch/murmurs && cd murmurs
uv tool install .            # the `murmurs` command
uv tool install ".[mcp]"     # with the MCP server
./install.sh                 # or: command, MCP server, skill and slash command for Claude Code
```

The program that runs it (your terminal, or the AI app) needs **Full Disk Access**: System
Settings, Privacy & Security, Full Disk Access.

## Command line

```sh
murmurs status                                  # counts, date range, hours
murmurs list --since 2026-11-01 --limit 20      # newest first
murmurs search "roof estimate"                  # every word, in one paragraph
murmurs search '"exact phrase"' --since 2026-10-01
murmurs show <id | id-prefix | exact title>     # transcript with [m:ss] marks
murmurs show <id> --start 600 --end 900         # ten to fifteen minutes in
murmurs export --out ~/voice-memos --dry-run    # one JSON per memo; prints counts only
```

Everything but `show` prints JSON. The first call reads the library (a few seconds for several
hundred recordings); after that only new or changed recordings are read. The text cache lives
in `~/Library/Caches/murmurs` (override with `--cache` or `MURMURS_CACHE`).

## MCP server

Local, stdio, read-only.

```sh
claude mcp add --scope user murmurs -- murmurs mcp
```

```json
{ "mcpServers": { "murmurs": { "command": "murmurs", "args": ["mcp"] } } }
```

| Tool | What it does |
|---|---|
| `library_status` | Counts, date range, total hours |
| `list_memos` | Newest first; filter by date, title, folder |
| `search_memos` | Paragraphs matching every word or a quoted phrase, with time into the recording |
| `get_memo` | Metadata and transcript; a time span or paged for long recordings |
| `get_audio_path` | Where the audio file is, for a player or a transcription tool |

## Skill and slash command

- `skills/apple-voice-memos/` is an [Agent Skill](https://agentskills.io) that teaches an
  assistant to search before reading, cite memo and time, and not guess who is speaking.
- `commands/voice-memos.md` is a Claude Code slash command: `/voice-memos what did I say about the roof`.

`./install.sh` links both into your Claude Code config.

## Library

```python
from murmurs import Store

store = Store()
store.stats()
store.list(since="2026-11-01", limit=10)
store.search("roof estimate")
store.get("Roof plan", start_s=600, end_s=900)["text"]
```

Lower level: `read_recordings()` returns every `Recording` (id, title, UTC time, local offset,
duration, folder, audio path); `extract(path)` returns Apple's transcript JSON;
`words_from_payload()` gives words with millisecond times; `paragraphs()` groups them.

## Export format

`murmurs export` writes `<out>/<year>/<id>.json`, mode 0600: `id`, `title`, `recorded_at`
(local time with offset), `recorded_at_utc`, `duration_s`, `folder`, `language`, `words`,
`speakers` (always `not identified`), `text`, `audio_path`. Re-runs write only what changed.

## Things to know

- **No speaker labels.** Apple's transcript does not say who is talking. A recording of a
  conversation reads as one stream. Every output says `speakers: not identified`.
- **Not every recording has a transcript.** Very short ones, older ones and any not yet
  downloaded from iCloud are listed with `has_transcript: false` and skipped by search.
- **Times.** `recorded_at` is the local time where the memo was recorded; the offset comes from
  the file name Apple gave it.
- **Apple can change the format.** If the database columns change, murmurs stops with
  `AppleSchemaChanged` instead of reading the wrong data.

## How it works

- `library.py` opens `CloudRecordings.db` read-only and reads a snapshot taken with SQLite's
  Online Backup API, so the live database is never locked or copied file by file.
- `tsrp.py` finds the transcript: a `tsrp` box in `.m4a` files (read by seeking, without loading
  the audio), a QuickTime metadata item in `.qta` files. Apple writes the JSON keys in either
  order; both are handled.
- `store.py` keeps the text cache current and does list, read and search over it.

## Credits

The reader was ported from Voice Vault, the author's own voice memo app. The `tsrp` format was
first described by Thomas Countz in
[Unlocking Apple Voice Memo Transcripts](https://thomascountz.com/2025/06/08/unlocking-apple-voice-memo-transcripts)
and implemented by [uasi/extract-apple-voice-memos-transcript](https://github.com/uasi/extract-apple-voice-memos-transcript)
and [jessedc/apple-voice-memos](https://github.com/jessedc/apple-voice-memos) (both 0BSD), which
were used to cross-check this implementation.

## Tests

```sh
python3 -m unittest discover -s tests   # synthetic data only
```

## License

[MIT](LICENSE)
