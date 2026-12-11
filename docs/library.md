# Python Library Reference

All core modules use the Python 3.10+ standard library only.

## Top-Level Exports (`murmurs`)

```python
from murmurs import (
    DEFAULT_LIBRARY,
    AppleLibraryUnreadable,
    AppleSchemaChanged,
    Cue,
    MemoNotFound,
    Recording,
    Store,
    Word,
    __version__,
    cues,
    extract,
    format_markdown,
    format_srt,
    format_vtt,
    paragraphs,
    read_recordings,
    words_from_payload,
)
```

---

## High-Level API: `Store`

`Store` manages a single-file stdlib SQLite FTS5 cache (`<cache>/murmurs-index.sqlite`, default `~/Library/Caches/murmurs` or `MURMURS_CACHE`), performs single-snapshot refreshes, and provides fast listing, lookup, slicing, and search.

```python
from pathlib import Path
from murmurs import DEFAULT_LIBRARY, Store

store = Store(
    library=DEFAULT_LIBRARY,  # optional custom Recordings directory
    cache=Path("/tmp/murmurs-cache"),  # optional custom cache directory
    include_deleted=False,  # exclude Apple "Recently Deleted" by default
)
```

### Methods

- `store.refresh() -> dict` — Single-snapshot incremental sync into `murmurs-index.sqlite` (pruning deleted/offloaded/untranscribed memos). Returns counts (`recordings`, `in_range`, `no_audio_here`, `no_transcript`, `unreadable`, `unchanged`, `written`).
- `store.recordings() -> list[Recording]` — Reads recordings from `CloudRecordings.db` (oldest first, excluding Recently Deleted unless `include_deleted=True`).
- `store.stats() -> dict` — Single-snapshot refresh + overview counts, first/last local ISO timestamps, and total hours.
- `store.list(since=None, until=None, title=None, folder=None, limit=25, offset=0, refresh=True) -> dict` — Returns `{"total": int, "memos": list[dict]}` newest-first.
- `store.find(memo: str) -> Recording` — Resolves by exact ID, unique 6+ char ID prefix, or exact case-insensitive title (newest wins on title tie). Raises `MemoNotFound` on missing or ambiguous prefix.
- `store.get(memo: str, start_s=None, end_s=None, max_chars=40000, offset_chars=0) -> dict` — Single-snapshot refresh + memo summary, `audio_path`, `text` (or `None`), optional `next_offset_chars`, and `"speakers": "not identified"`.
- `store.get_words(memo: str) -> tuple[Recording, list[Word]]` — Extracts word-level millisecond timings directly from the recording for SRT/WebVTT rendering.
- `store.search(query: str, since=None, until=None, limit=20, context=1) -> dict` — SQLite FTS5-accelerated paragraph search for all words or `"exact phrase"`. Returns `memos_matched`, `returned`, `hits`, and `"speakers": "not identified"`.

---

## Low-Level API

### `murmurs.library`

- `read_recordings(library: Path = DEFAULT_LIBRARY, include_deleted: bool = False) -> list[Recording]` — Snapshots `CloudRecordings.db` via SQLite's Online Backup API into a temporary directory, validates required Core Data columns, excludes Recently Deleted rows (`ZEVICTIONDATE IS NOT NULL`) unless `include_deleted=True`, and returns `Recording` objects oldest-first.
- `Recording` dataclass fields:
  - `id: str` (lowercase Apple `ZUNIQUEID`, stable across renames)
  - `title: str` (`ZENCRYPTEDTITLE`, `ZCUSTOMLABEL`, `ZCUSTOMLABELFORSORTING`, or `"Untitled"`)
  - `recorded_at: datetime` (UTC)
  - `utc_offset_minutes: int | None` (inferred from Apple's local timestamp filename)
  - `duration_s: float | None`
  - `folder: str | None`
  - `path: Path | None` (`None` if audio is not on this Mac / offloaded to iCloud)
  - `deleted_at: datetime | None` (UTC eviction timestamp when in Recently Deleted, else `None`)
  - `local_iso` property — ISO 8601 wall-clock timestamp with offset.

### `murmurs.tsrp`

- `extract(path: Path) -> dict[str, Any] | None` — Extracts Apple's transcript JSON via pure box-seeking for both `.m4a` (`tsrp` box) and `.qta` (QuickTime `meta → keys + ilst → data` keyed `com.apple.VoiceMemos.tsrp`), falling back to bounded metadata window scanning if needed.
- `words_from_payload(parsed: dict[str, Any]) -> tuple[list[Word], str | None]` — Parses both Apple's `runs`/`attributeTable` schema and legacy flat-list schema into `(words, bcp47_language)`.
- `Word(text: str, start_ms: int, end_ms: int)` — NamedTuple for each timed token.
- `Cue(start_ms: int, end_ms: int, text: str)` — NamedTuple for each timed caption/paragraph cue.
- `cues(words: list[Word], gap_ms: int = 1500, max_words: int = 120) -> list[Cue]` — Groups words into timed cues.
- `paragraphs(words: list[Word], gap_ms: int = 1500, max_words: int = 120) -> list[tuple[int, str]]` — Groups words into `(start_ms, paragraph_text)` tuples.

### `murmurs.export`

- `export.run(out: Path, library: Path = DEFAULT_LIBRARY, since: datetime | None = None, dry_run: bool = False, prune: bool = False, fmt: str = "json", include_deleted: bool = False) -> dict` — Incrementally writes `<out>/<year>/<id>.<fmt>` (`json`, `md`, `vtt`, or `srt`) with mode `0600`.
- `export.format_srt(words: list[Word], gap_ms: int = 1200, max_words: int = 18) -> str` — Formats timed words as SubRip (`.srt`).
- `export.format_vtt(words: list[Word], gap_ms: int = 1200, max_words: int = 18) -> str` — Formats timed words as WebVTT (`.vtt`).
- `export.format_markdown(doc: dict) -> str` — Formats an export document as Markdown with YAML frontmatter.
- `export.build(rec: Recording) -> dict | None` — Builds the `schema: 2` export dictionary for a single `Recording`.
- `export.parse_since(value: str) -> datetime` — Parses `YYYY-MM-DD` as a UTC `datetime`.

### `murmurs.doctor`

- `doctor.run(library: Path = DEFAULT_LIBRARY, cache: Path = DEFAULT_CACHE, include_deleted: bool = False) -> dict` — Read-only environment check returning `{"ok": bool, "murmurs_version": str, "checks": {...}}`.

---

## Exceptions

| Exception | Base Class | When Raised |
|---|---|---|
| `AppleLibraryUnreadable` | `RuntimeError` | Database missing, Full Disk Access denied, or SQLite backup failed after retries |
| `AppleSchemaChanged` | `RuntimeError` | Required columns in `ZCLOUDRECORDING` or `ZFOLDER` are missing |
| `MemoNotFound` | `LookupError` | No matching ID/prefix/title, or ID prefix matches multiple memos |
