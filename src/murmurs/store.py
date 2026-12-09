"""List, read and search memos backed by a single-file stdlib SQLite FTS5 cache.

Each call acquires a cache directory lock, takes at most one read-only snapshot of Apple's
``CloudRecordings.db``, updates only new or changed recordings in ``<cache>/murmurs-index.sqlite``
(mode 0600 inside a 0700 directory), and reads atomically under the same lock.
"""
from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from . import export
from .library import DEFAULT_LIBRARY, Recording, read_recordings
from .tsrp import Word, extract, words_from_payload

DEFAULT_CACHE = Path(os.environ.get("MURMURS_CACHE") or Path.home() / "Library/Caches/murmurs")
INDEX_NAME = "murmurs-index.sqlite"
INDEX_DELETED_NAME = "murmurs-index-all.sqlite"
INDEX_SCHEMA = "4"
INDEX_APP = "murmurs"
_TIMESTAMP_PREFIX = re.compile(r"^\[(?:(\d+):)?(\d+):(\d{2})\]\s*")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CORRUPT_MARKERS = ("not a database", "malformed", "corrupt")


class MemoNotFound(LookupError):
    pass


def _validate_date(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    if not _ISO_DATE.match(value):
        raise ValueError(f"{name} must be YYYY-MM-DD, got {value!r}")
    datetime.strptime(value, "%Y-%m-%d")
    return value


def _validate_non_negative(value: int, name: str, minimum: int = 0) -> None:
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")


def _strip_timestamp(line: str) -> str:
    return _TIMESTAMP_PREFIX.sub("", line, count=1)


def _plain_text(text: str) -> str:
    return "\n".join(_strip_timestamp(ln) for ln in text.split("\n"))


def _fts_words_query(words: list[str]) -> str:
    return " AND ".join(f'"{w.replace(chr(34), chr(34) * 2)}"*' for w in words)


def _init_schema(conn: sqlite3.Connection, library_id: str) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memos (
            row_id INTEGER PRIMARY KEY AUTOINCREMENT,
            id TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            recorded_at_utc TEXT NOT NULL,
            duration_s REAL,
            folder TEXT,
            language TEXT,
            words INTEGER NOT NULL,
            audio_path TEXT,
            signature TEXT NOT NULL,
            has_transcript INTEGER NOT NULL,
            text TEXT,
            plain_text TEXT
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memos_fts USING fts5(
            title,
            plain_text,
            tokenize='unicode61 remove_diacritics 0'
        );
        """
    )
    conn.executemany(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        [("app", INDEX_APP), ("schema", INDEX_SCHEMA), ("library", library_id)],
    )


def _unlink_sqlite_with_sidecars(db_path: Path) -> None:
    for suffix in ("", "-journal", "-wal", "-shm"):
        Path(f"{db_path}{suffix}").unlink(missing_ok=True)


def _cleanup_legacy_v1_cache(cache_dir: Path) -> None:
    """Clean up legacy v0.1 per-file JSON cache entries when migrating to SQLite."""
    skip_path = cache_dir / ".skipped.json"
    if not skip_path.exists() or skip_path.is_symlink():
        return
    for year_dir in cache_dir.iterdir():
        if year_dir.is_symlink() or not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        for cached in year_dir.glob("*.json"):
            if not cached.is_symlink() and export._is_murmurs_export_json(cached):
                cached.unlink(missing_ok=True)
    skip_path.unlink(missing_ok=True)


def _open_private_sqlite(db_path: Path) -> sqlite3.Connection:
    if db_path.is_symlink():
        raise ValueError(f"Refusing to follow symlinked cache database: {db_path}")
    fd = os.open(db_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA secure_delete = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def _connect_writable_index(db_path: Path, library_id: str) -> sqlite3.Connection:
    """Open or initialize a murmurs-owned SQLite FTS5 cache under the directory lock.

    Never unlinks an unrelated database or a healthy locked database.
    """
    rebuild = False
    if db_path.exists():
        try:
            conn = _open_private_sqlite(db_path)
        except sqlite3.DatabaseError as e:
            if any(m in str(e).lower() for m in _CORRUPT_MARKERS):
                rebuild = True
            else:
                raise
        else:
            try:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
                if not tables:
                    _init_schema(conn, library_id)
                    conn.commit()
                    return conn
                if "meta" not in tables:
                    conn.close()
                    raise RuntimeError(f"Refusing to overwrite non-murmurs SQLite database: {db_path}")
                meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
                if meta.get("app") != INDEX_APP:
                    conn.close()
                    raise RuntimeError(f"Refusing to overwrite non-murmurs SQLite database: {db_path}")
                if (
                    meta.get("schema") == INDEX_SCHEMA
                    and meta.get("library") == library_id
                    and {"memos", "memos_fts"}.issubset(tables)
                ):
                    return conn
                conn.close()
                rebuild = True
            except sqlite3.DatabaseError as e:
                conn.close()
                if any(m in str(e).lower() for m in _CORRUPT_MARKERS):
                    rebuild = True
                else:
                    raise
    if rebuild:
        _unlink_sqlite_with_sidecars(db_path)
    conn = _open_private_sqlite(db_path)
    _init_schema(conn, library_id)
    conn.commit()
    return conn


def _connect_readonly_index(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.exists() or db_path.is_symlink():
        return None
    try:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
        if meta.get("app") != INDEX_APP or meta.get("schema") != INDEX_SCHEMA:
            conn.close()
            return None
        return conn
    except sqlite3.DatabaseError:
        return None


class Store:
    def __init__(
        self,
        library: Path = DEFAULT_LIBRARY,
        cache: Path = DEFAULT_CACHE,
        include_deleted: bool = False,
    ):
        self.library = Path(library)
        self.cache = Path(cache)
        self.include_deleted = include_deleted

    @property
    def index_path(self) -> Path:
        return self.cache / (INDEX_DELETED_NAME if self.include_deleted else INDEX_NAME)

    def recordings(self) -> list[Recording]:
        return read_recordings(self.library, include_deleted=self.include_deleted)

    def _sync_unlocked(self, conn: sqlite3.Connection) -> tuple[list[Recording], dict]:
        """Take one Apple snapshot and update ``conn`` in place. Caller must hold ``_dir_lock``."""
        recs = self.recordings()
        counts = {
            "recordings": len(recs),
            "in_range": len(recs),
            "no_audio_here": 0,
            "no_transcript": 0,
            "unreadable": 0,
            "unchanged": 0,
            "written": 0,
        }
        existing = {
            r["id"]: (r["row_id"], r["signature"], bool(r["has_transcript"]))
            for r in conn.execute("SELECT row_id, id, signature, has_transcript FROM memos")
        }
        live_ids = {rec.id for rec in recs}
        stale_ids = set(existing) - live_ids
        deleted_any = False
        for stale_id in stale_ids:
            row_id = existing[stale_id][0]
            conn.execute("DELETE FROM memos_fts WHERE rowid = ?", (row_id,))
            conn.execute("DELETE FROM memos WHERE row_id = ?", (row_id,))
            deleted_any = True

        for rec in recs:
            prev = existing.get(rec.id)
            if rec.path is None:
                counts["no_audio_here"] += 1
                sig = export.signature(rec)
                if prev is None or prev[1] != sig or prev[2]:
                    if prev is not None and prev[2]:
                        deleted_any = True
                    self._upsert_row(conn, rec, sig, None, prev[0] if prev else None)
                continue
            try:
                sig = export.signature(rec)
            except OSError:
                counts["unreadable"] += 1
                if prev is not None and prev[2]:
                    deleted_any = True
                    self._clear_transcript(conn, prev[0])
                continue
            if prev is not None and prev[1] == sig:
                if prev[2]:
                    counts["unchanged"] += 1
                else:
                    counts["no_transcript"] += 1
                continue
            try:
                doc = export.build(rec)
            except (OSError, ValueError, OverflowError, RecursionError):
                counts["unreadable"] += 1
                if prev is not None and prev[2]:
                    deleted_any = True
                    self._clear_transcript(conn, prev[0])
                continue
            if doc is None:
                counts["no_transcript"] += 1
                if prev is not None and prev[2]:
                    deleted_any = True
                self._upsert_row(conn, rec, sig, None, prev[0] if prev else None)
                continue
            counts["written"] += 1
            self._upsert_row(conn, rec, sig, doc, prev[0] if prev else None)

        if deleted_any:
            conn.execute("INSERT INTO memos_fts(memos_fts) VALUES('optimize')")
        conn.commit()
        return recs, counts

    @staticmethod
    def _clear_transcript(conn: sqlite3.Connection, row_id: int) -> None:
        conn.execute("DELETE FROM memos_fts WHERE rowid = ?", (row_id,))
        conn.execute("UPDATE memos SET has_transcript = 0, words = 0, text = NULL, plain_text = NULL, signature = '' WHERE row_id = ?", (row_id,))

    @staticmethod
    def _upsert_row(
        conn: sqlite3.Connection,
        rec: Recording,
        sig: str,
        doc: dict | None,
        existing_row_id: int | None,
    ) -> None:
        has_tx = 1 if doc is not None else 0
        text = doc["text"] if doc is not None else None
        plain = _plain_text(text) if text is not None else None
        params = (
            rec.title,
            rec.local_iso,
            rec.recorded_at.isoformat(timespec="seconds"),
            round(rec.duration_s, 1) if rec.duration_s is not None else None,
            rec.folder,
            doc["language"] if doc is not None else None,
            doc["words"] if doc is not None else 0,
            str(rec.path) if rec.path else None,
            sig,
            has_tx,
            text,
            plain,
        )
        if existing_row_id is not None:
            conn.execute("DELETE FROM memos_fts WHERE rowid = ?", (existing_row_id,))
            conn.execute(
                """
                UPDATE memos SET
                    title = ?, recorded_at = ?, recorded_at_utc = ?, duration_s = ?, folder = ?,
                    language = ?, words = ?, audio_path = ?, signature = ?, has_transcript = ?,
                    text = ?, plain_text = ?
                WHERE row_id = ?
                """,
                (*params, existing_row_id),
            )
            row_id = existing_row_id
        else:
            cur = conn.execute(
                """
                INSERT INTO memos (
                    id, title, recorded_at, recorded_at_utc, duration_s, folder,
                    language, words, audio_path, signature, has_transcript, text, plain_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rec.id, *params),
            )
            row_id = cur.lastrowid
        if plain is not None:
            conn.execute(
                "INSERT INTO memos_fts (rowid, title, plain_text) VALUES (?, ?, ?)",
                (row_id, rec.title, plain),
            )

    def _with_synced_index(self, fn):
        """Acquire cache lock, sync once, execute ``fn(conn, recs, counts)`` atomically."""
        export._check_non_overlapping(self.cache, self.library)
        library_id = str(self.library.resolve())
        with export._dir_lock(self.cache, enabled=True):
            _cleanup_legacy_v1_cache(self.cache)
            conn = _connect_writable_index(self.index_path, library_id)
            try:
                recs, counts = self._sync_unlocked(conn)
                return fn(conn, recs, counts)
            finally:
                conn.close()

    def refresh(self) -> dict:
        """Bring the SQLite FTS5 cache up to date and prune stale entries. Returns counts."""
        return self._with_synced_index(lambda _conn, _recs, counts: counts)

    def list(
        self,
        since: str | None = None,
        until: str | None = None,
        title: str | None = None,
        folder: str | None = None,
        limit: int = 25,
        offset: int = 0,
        refresh: bool = True,
    ) -> dict:
        """Newest first. Dates are YYYY-MM-DD in the recording's local time."""
        since = _validate_date(since, "since")
        until = _validate_date(until, "until")
        _validate_non_negative(limit, "limit", minimum=1)
        _validate_non_negative(offset, "offset")

        def build_list(recs: list[Recording], word_counts: dict[str, int]) -> dict:
            rows = []
            for rec in reversed(recs):
                day = rec.local_iso[:10]
                if (since and day < since) or (until and day > until):
                    continue
                if title and title.lower() not in rec.title.lower():
                    continue
                if folder and (rec.folder or "").lower() != folder.lower():
                    continue
                w = word_counts.get(rec.id)
                rows.append(summary(rec, {"words": w} if w is not None else None))
            return {"total": len(rows), "memos": rows[offset:offset + limit]}

        if refresh:
            return self._with_synced_index(
                lambda conn, recs, _c: build_list(
                    recs,
                    {r["id"]: r["words"] for r in conn.execute("SELECT id, words FROM memos WHERE has_transcript = 1")},
                )
            )
        recs = self.recordings()
        conn = _connect_readonly_index(self.index_path)
        word_counts: dict[str, int] = {}
        if conn is not None:
            try:
                word_counts = {
                    r["id"]: r["words"] for r in conn.execute("SELECT id, words FROM memos WHERE has_transcript = 1")
                }
            finally:
                conn.close()
        return build_list(recs, word_counts)

    def _find_in(self, recs: list[Recording], memo: str) -> Recording:
        key = memo.strip().lower()
        hits = [r for r in recs if r.id == key] or [r for r in recs if len(key) >= 6 and r.id.startswith(key)]
        if len(hits) > 1:
            raise MemoNotFound(f"id prefix {memo!r} matches {len(hits)} memos; use more characters")
        if not hits:
            hits = [r for r in recs if r.title.lower() == key][-1:]
        if not hits:
            raise MemoNotFound(f"no memo with id or title {memo!r}")
        return hits[0]

    def find(self, memo: str) -> Recording:
        """By id, unique id prefix, or exact title (the newest wins on a title tie)."""
        return self._find_in(self.recordings(), memo)

    def get(
        self,
        memo: str,
        start_s: int | None = None,
        end_s: int | None = None,
        max_chars: int = 40000,
        offset_chars: int = 0,
    ) -> dict:
        """Metadata and transcript text. start_s/end_s keep only paragraphs starting in that
        span; long transcripts are paged with offset_chars and next_offset_chars."""
        if start_s is not None:
            _validate_non_negative(start_s, "start_s")
        if end_s is not None:
            _validate_non_negative(end_s, "end_s")
        if start_s is not None and end_s is not None and start_s > end_s:
            raise ValueError(f"start_s ({start_s}) must be <= end_s ({end_s})")
        _validate_non_negative(max_chars, "max_chars", minimum=1)
        _validate_non_negative(offset_chars, "offset_chars")

        def run_get(conn: sqlite3.Connection, recs: list[Recording], _c: dict) -> dict:
            rec = self._find_in(recs, memo)
            row = conn.execute("SELECT * FROM memos WHERE id = ? AND has_transcript = 1", (rec.id,)).fetchone()
            doc = dict(row) if row is not None else None
            out = summary(rec, doc)
            out["audio_path"] = str(rec.path) if rec.path else None
            out["speakers"] = "not identified"
            if doc is None:
                out["text"] = None
                return out
            out["recorded_at_utc"] = doc["recorded_at_utc"]
            out["language"] = doc["language"]
            lines = doc["text"].split("\n")
            if start_s is not None or end_s is not None:
                lines = [
                    ln
                    for ln in lines
                    if (start_s or 0) <= line_seconds(ln) <= (end_s if end_s is not None else 10**9)
                ]
            text = "\n".join(lines)
            out["text"] = text[offset_chars:offset_chars + max_chars]
            if offset_chars + max_chars < len(text):
                out["next_offset_chars"] = offset_chars + max_chars
            return out

        return self._with_synced_index(run_get)

    def get_words(self, memo: str) -> tuple[Recording, list[Word]]:
        """Extract timed words directly from the audio file for subtitle (SRT/VTT) rendering."""
        rec = self.find(memo)
        if rec.path is None:
            return rec, []
        parsed = extract(rec.path)
        if parsed is None:
            return rec, []
        words, _ = words_from_payload(parsed)
        return rec, words

    def search(
        self,
        query: str,
        since: str | None = None,
        until: str | None = None,
        limit: int = 20,
        context: int = 1,
    ) -> dict:
        """Paragraphs containing every word of the query (or the exact substring phrase if quoted),
        case-insensitive, newest memo first, with `context` paragraphs either side."""
        since = _validate_date(since, "since")
        until = _validate_date(until, "until")
        _validate_non_negative(limit, "limit", minimum=1)
        _validate_non_negative(context, "context")

        def run_search(conn: sqlite3.Connection, recs: list[Recording], _c: dict) -> dict:
            q = query.strip()
            phrase = q[1:-1].lower() if len(q) > 2 and q[0] == q[-1] == '"' else None
            words = re.findall(r"\w+", q.lower())
            if not words:
                return {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"}

            if phrase is not None:
                rows = conn.execute(
                    "SELECT id, text FROM memos WHERE has_transcript = 1 AND instr(lower(plain_text), ?) > 0",
                    (phrase,),
                )
            else:
                rows = conn.execute(
                    "SELECT m.id, m.text FROM memos m JOIN memos_fts f ON f.rowid = m.row_id "
                    "WHERE m.has_transcript = 1 AND f.plain_text MATCH ?",
                    (_fts_words_query(words),),
                )
            docs = {r["id"]: r["text"] for r in rows}
            if not docs:
                return {"memos_matched": 0, "returned": 0, "hits": [], "speakers": "not identified"}

            hits, memos = [], 0
            for rec in reversed(recs):
                if rec.id not in docs:
                    continue
                day = rec.local_iso[:10]
                if (since and day < since) or (until and day > until):
                    continue
                lines = docs[rec.id].split("\n")
                found = False
                for i, ln in enumerate(lines):
                    low = _strip_timestamp(ln).lower()
                    if (phrase in low) if phrase else all(re.search(rf"\b{re.escape(w)}", low) for w in words):
                        found = True
                        if len(hits) < limit:
                            hits.append(
                                {
                                    "id": rec.id,
                                    "title": rec.title,
                                    "recorded_at": rec.local_iso,
                                    "at_s": line_seconds(ln),
                                    "text": "\n".join(lines[max(0, i - context):i + context + 1]),
                                }
                            )
                memos += found
            return {"memos_matched": memos, "returned": len(hits), "hits": hits, "speakers": "not identified"}

        return self._with_synced_index(run_search)

    def stats(self) -> dict:
        def run_stats(conn: sqlite3.Connection, recs: list[Recording], counts: dict) -> dict:
            with_text = conn.execute("SELECT COUNT(*) FROM memos WHERE has_transcript = 1").fetchone()[0]
            return {
                "library": str(self.library),
                "cache": str(self.cache),
                "recordings": len(recs),
                "with_transcript": with_text,
                "without_transcript": len(recs) - with_text,
                "audio_not_on_this_mac": counts["no_audio_here"],
                "first": recs[0].local_iso if recs else None,
                "last": recs[-1].local_iso if recs else None,
                "hours": round(sum(r.duration_s or 0 for r in recs) / 3600, 1),
            }

        return self._with_synced_index(run_stats)


def summary(rec: Recording, doc: dict | None) -> dict:
    out = {
        "id": rec.id,
        "title": rec.title,
        "recorded_at": rec.local_iso,
        "duration_s": round(rec.duration_s, 1) if rec.duration_s is not None else None,
        "folder": rec.folder,
        "has_transcript": doc is not None,
        "words": doc["words"] if doc else 0,
        "audio_on_this_mac": rec.path is not None,
    }
    if rec.deleted_at is not None:
        out["deleted_at"] = rec.deleted_at.isoformat(timespec="seconds")
    return out


def line_seconds(line: str) -> int:
    m = _TIMESTAMP_PREFIX.match(line)
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
