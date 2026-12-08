# Python Library Reference

All core modules use the Python 3.10+ standard library only.

## Top-Level Exports (`murmurs`)

```python
from murmurs import (
    DEFAULT_LIBRARY,
    AppleLibraryUnreadable,
    AppleSchemaChanged,
    MemoNotFound,
    Recording,
    Store,
    Word,
    __version__,
    extract,
    paragraphs,
    read_recordings,
    words_from_payload,
)
```

---

## High-Level API: `Store`

`Store` manages an incremental JSON cache (default `~/Library/Caches/murmurs` or `MURMURS_CACHE`) and provides fast listing, lookup, slicing, and search.

```python
from pathlib import Path
from murmurs import DEFAULT_LIBRARY, Store

store = Store(
    library=DEFAULT_LIBRARY,  # optional custom Recordings directory
    cache=Path("/tmp/murmurs-cache"),  # optional custom cache directory
)
```

### Methods

- `store.refresh() -> dict` — Incrementally updates the text cache; returns export counts (`recordings`, `in_range`, `no_audio_here`, `no_transcript`, `unchanged`, `written`).
- `store.recordings() -> list[Recording]` — Reads all recordings from `CloudRecordings.db` (oldest first).
- `store.stats() -> dict` — Refreshes cache and returns overview counts, first/last local ISO timestamps, and total hours.
- `store.list(since=None, until=None, title=None, folder=None, limit=25, offset=0, refresh=True) -> dict` — Returns `{"total": int, "memos": list[dict]}` newest-first.
- `store.find(memo: str) -> Recording` — Resolves by exact ID, unique 6+ char ID prefix, or exact case-insensitive title (newest wins on title tie). Raises `MemoNotFound` on missing or ambiguous prefix.
- `store.get(memo: str, start_s=None, end_s=None, max_chars=40000, offset_chars=0) -> dict` — Returns memo summary, `audio_path`, `text` (or `None`), optional `next_offset_chars`, and `"speakers": "not identified"`.
- `store.search(query: str, since=None, until=None, limit=20, context=1) -> dict` — Searches paragraphs for all words or `"exact phrase"`. Returns `memos_matched`, `returned`, `hits`, and `"speakers": "not identified"`.

---

## Low-Level API

### `murmurs.library`

- `read_recordings(library: Path = DEFAULT_LIBRARY) -> list[Recording]` — Snapshots `CloudRecordings.db` via SQLite's Online Backup API into a temporary directory, validates required Core Data columns, and returns `Recording` objects oldest-first.
- `Recording` dataclass fields:
  - `id: str` (lowercase Apple `ZUNIQUEID`, stable across renames)
  - `title: str`
  - `recorded_at: datetime` (UTC)
  - `utc_offset_minutes: int | None` (inferred from Apple's local timestamp filename)
  - `duration_s: float | None`
  - `folder: str | None`
  - `path: Path | None` (`None` if audio is not on this Mac / offloaded to iCloud)
  - `local_iso` property — ISO 8601 wall-clock timestamp with offset.

### `murmurs.tsrp`

- `extract(path: Path) -> dict[str, Any] | None` — Extracts Apple's transcript JSON from an `.m4a` (seeks `tsrp` box without reading audio payload) or `.qta` (QuickTime metadata fallback).
- `words_from_payload(parsed: dict[str, Any]) -> tuple[list[Word], str | None]` — Parses both Apple's `runs`/`attributeTable` schema and legacy flat-list schema into `(words, bcp47_language)`.
- `Word(text: str, start_ms: int, end_ms: int)` — NamedTuple for each timed token.
- `paragraphs(words: list[Word], gap_ms: int = 1500, max_words: int = 120) -> list[tuple[int, str]]` — Groups words into `(start_ms, paragraph_text)` tuples at pauses (`>= gap_ms`) or sentence boundaries after `max_words`.

### `murmurs.export`

- `export.run(out: Path, library: Path = DEFAULT_LIBRARY, since: datetime | None = None, dry_run: bool = False) -> dict` — Incrementally writes `<out>/<year>/<id>.json` (`0600`) and `<out>/.skipped.json`.
- `export.build(rec: Recording) -> dict | None` — Builds the `schema: 2` export dictionary for a single `Recording`.
- `export.parse_since(value: str) -> datetime` — Parses `YYYY-MM-DD` as a UTC `datetime`.

---

## Exceptions

| Exception | Base Class | When Raised |
|---|---|---|
| `AppleLibraryUnreadable` | `RuntimeError` | Database missing, Full Disk Access denied, or SQLite backup failed after retries |
| `AppleSchemaChanged` | `RuntimeError` | Required columns in `ZCLOUDRECORDING` or `ZFOLDER` are missing |
| `MemoNotFound` | `LookupError` | No matching ID/prefix/title, or ID prefix matches multiple memos |
