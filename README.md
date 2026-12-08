# apple-voice-memos-sync

Reads Apple Voice Memos on a Mac, read-only, and exports each recording's **built-in Apple
transcript** as text. No transcription engine, no network, no dependencies (Python standard
library only). Audio never leaves the library; only text is written.

## Use

```sh
# count only: what would be exported
PYTHONPATH=src python3 -m apple_voice_memos export --out ~/voice-memos-export --dry-run

# export memos recorded since a date; re-runs write only new or changed memos
PYTHONPATH=src python3 -m apple_voice_memos export --out ~/voice-memos-export --since 2026-11-08
```

The command prints counts, never content:

```json
{"dry_run": false, "recordings": 596, "in_range": 28, "no_audio_here": 2, "no_transcript": 1, "unchanged": 0, "written": 25}
```

The program that runs it (Terminal, or `/bin/sh` for a launchd job) needs **Full Disk Access**.

## Output

One file per memo at `<out>/<year>/<id>.json`, mode 0600:

| Field | Meaning |
|---|---|
| `id` | Apple's unique id for the recording; stable when the memo is renamed |
| `title` | The title shown in Voice Memos |
| `recorded_at` | Local time with offset at recording (offset derived from the file name) |
| `recorded_at_utc` | The same instant in UTC |
| `duration_s`, `folder`, `language`, `words` | As stored by Apple |
| `speakers` | Always `not identified`: Apple's transcript has no speaker labels, so a recording of a conversation must not be read as one person talking |
| `text` | Paragraphs, each starting with its `[m:ss]` time; a new paragraph after a pause of 1.5 s |

## As a library

```python
from apple_voice_memos import read_recordings, extract, words_from_payload
for rec in read_recordings():
    parsed = extract(rec.path) if rec.path else None
    words, language = words_from_payload(parsed) if parsed else ([], None)
```

## How it works

- `library.py` opens `CloudRecordings.db` read-only and reads a snapshot taken with SQLite's
  Online Backup API, so the live database is never copied file by file or locked. It stops with
  `AppleSchemaChanged` if Apple changes the columns it needs.
- `tsrp.py` finds the transcript JSON: a `tsrp` box in `.m4a` files, a QuickTime metadata item
  in `.qta` files. Apple writes the JSON keys in either order; both are handled.

## What it does not do

- Recordings with no Apple transcript are counted and skipped (very short ones, older ones, and
  any not yet downloaded from iCloud). It does not transcribe audio.
- A memo deleted in Voice Memos is not removed from the output.
- It never writes to the Voice Memos library.

## Prior art

| Source | What was taken |
|---|---|
| Voice Vault (`thoughtpunch/voicememos`, `voicevault/apple/`) | The reader was ported from here: box walk, snapshot read, time-zone offset from the file name |
| [jessedc/apple-voice-memos](https://github.com/jessedc/apple-voice-memos) and [uasi/extract-apple-voice-memos-transcript](https://github.com/uasi/extract-apple-voice-memos-transcript) (0BSD) | Cross-check of the `tsrp` format and the database columns |
| [Unlocking Apple Voice Memo Transcripts](https://thomascountz.com/2025/06/08/unlocking-apple-voice-memo-transcripts) | Format description |

No existing tool above a few dozen stars reads these transcripts, and the Voice Vault reader and
the 0BSD script each missed part of this library's recordings (key order, `.qta`), so the reader
is its own small library here.

## Tests

```sh
python3 -m unittest discover -s tests   # synthetic data only
```
